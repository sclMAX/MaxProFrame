---
title: Scripting MaxProFrame without the GUI
owner: sclMAX
sources:
  - freecad/maxproframe/profile_factory.py
  - freecad/maxproframe/profile.py
  - freecad/maxproframe/profile_chain.py
  - freecad/maxproframe/bent_axis.py
  - freecad/maxproframe/describe.py
  - freecad/maxproframe/_utils.py
  - freecad/maxproframe/create_end_miter_tool.py
  - freecad/maxproframe/create_extend_cut_tool.py
  - freecad/maxproframe/create_notch_tool.py
  - freecad/maxproframe/create_extruded_cutout_tool.py
  - freecad/maxproframe/trimmed_profile.py
  - freecad/maxproframe/miter_joints.py
  - freecad/maxproframe/user_units.py
  - freecad/maxproframe/extruded_cutout.py
  - freecad/maxproframe/drill_hole.py
  - freecad/maxproframe/folded_bar.py
  - freecad/maxproframe/folded_corner.py
  - freecad/maxproframe/folded_chain.py
  - freecad/maxproframe/folded_bent.py
  - freecad/maxproframe/unfolded_bent.py
  - freecad/maxproframe/unfolded_geometry.py
  - freecad/maxproframe/interlock.py
  - freecad/maxproframe/tab_interlock.py
  - freecad/maxproframe/miter_finger_interlock.py
  - freecad/maxproframe/profile_pattern.py
  - freecad/maxproframe/create_link.py
  - freecad/maxproframe/parametric_line.py
  - freecad/maxproframe/populate_ids.py
  - freecad/maxproframe/create_bom.py
  - freecad/maxproframe/best_fit.py
  - freecad/maxproframe/view_restore.py
  - freecad/maxproframe/proxy_restore.py
  - freecad/maxproframe/observers.py
  - freecad/maxproframe/agent_tools.py
  - freecad/maxproframe/agent/skill.md
verified: a65d5221
status: current
---

# Scripting MaxProFrame without the GUI

The modeling and output commands of MaxProFrame have a public Python function behind them, a *factory*, that takes
explicit inputs instead of the selection and the task panel. Scripts and AI agents call these functions to build
frames, cuts, holes, folded bars and the BOM, with or without the GUI. Create Balloons, Refresh Balloons, Piece Table
and the library manager still need the GUI. This page covers the conventions they share, each factory, `describe()`,
a complete example, and the adapter for MaxFCAgent.

## Running under freecadcmd

`freecadcmd` is FreeCAD without the GUI. It runs a Python file given on its command line:

```bash
freecadcmd frame.py
# From the AppImage:
./FreeCAD_1.1.4-Linux-x86_64-py311.AppImage freecadcmd frame.py
```

With MaxProFrame installed (Addon Manager or the `Mod` folder), the factories import as
`freecad.maxproframe.<module>`. To run a checkout that is not installed, put it first on the package path:

```python
import freecad

freecad.__path__.insert(0, "/path/to/MaxProFrame/freecad")
```

These modules import without `FreeCADGui` (`tests/test_headless_import.py` checks them): `profile_factory`,
`describe`, `create_end_miter_tool`, `create_extend_cut_tool`, `create_notch_tool`, `create_extruded_cutout_tool`,
`drill_hole`, `folded_bar`, `folded_corner`, `interlock`, `tab_interlock`, `miter_finger_interlock`,
`profile_pattern`, `create_link`, `parametric_line`, `populate_ids`, `create_bom`, `library_manager`,
`section_library`, `profile` and `agent_tools`. With the GUI, the same calls work in FreeCAD's Python console: the
task panels call these functions too.

Save the result with `doc.saveAs("/path/to/frame.FCStd")`. A document saved by `freecadcmd` has no view data: when the GUI
opens it, MaxProFrame gives its objects their icons, colour and visibility
([view restore](features/recompute-and-observers/flows.md#a-document-built-without-the-gui-opens-in-the-gui)).

## Conventions

### References

- **An object** is the document object itself or a string. A string is looked up in `doc` (by default the active
  document): first as a Name, then as a Label. A Label that two objects share is refused, and the message lists
  their Names; Names are always unique, so prefer them. Four arguments take the object only, not a string: the piece or
  face of `make_cutout_sketch` and `make_extruded_cutout`, the `sketch` of the second one, and `parent` in `make_profile`.
  So do the `doc_profiles` and `doc_links` of `populate_ids`.
- **A sub-element** is a name of the object's shape: `"EdgeN"`, `"FaceN"` or `"VertexN"`. A path into a Part or a
  Link, such as `"Box.Edge3"`, names the element of the object it ends at. Names are checked against the shape, so
  recompute the object before you reference its elements.
- **A reference to an element** is a pair: `(object, "Face3")`. Some factories also take a list of names, such as
  `make_profile`'s `(sketch, ["Edge1", "Edge3"])`; each signature below gives the form.
- **Round trip.** Every reference `describe()` returns, `{"name": Name, "label": Label, "sub": "Face3"}`, gives
  `(ref["name"], ref["sub"])`, which the factories accept unchanged where they take an element, paths included. The two
  cutout functions need `(doc.getObject(ref["name"]), ref["sub"])` and no path.
- When a factory takes several objects, it may look up the later Names in the document of the first object; its
  docstring says which.

### Units and coordinates

Lengths are in mm, angles in degrees and linear weights in kg/m. Points, such as the `point=` of a click on a Folded
Bar and every point `describe()` returns, are global coordinates: the placements of the Parts and Bodies holding an
object are applied.

### Errors

A wrong reference, name or option raises `ValueError` before anything is created, and the message names the valid options,
or the closest ones when there are many:

```text
Unknown family 'Square Holow'. Closest: Square Hollow, ...
'Edge9' is not an edge of Sketch. Valid: Edge1..Edge4
No object named or labelled 'Profile_00' in document 'Frame'. Closest: Profile_000, ...
```

Fix the argument and call again: the document is as it was. `make_tab_interlock` and `make_miter_fingers` raise
`InterlockError`, a `ValueError`, for a joint the fingers or tabs do not fit, also before anything is created. The messages
are in the [error catalog](operations/errors.md#arguments-of-the-make_-functions).

These errors leave something in the document. Without a transaction to abort, remove it yourself:

- `make_folded_bar` checks the `joint` of its corners after it made the bar: an unknown one leaves the bar and the corners
  before it ([folded bars](features/folded-bars/flows.md#checks-of-the-make_-functions)).
- `make_cutout_sketch` does not check the face of a straight piece: a wrong name raises with the sketch already made.
- A plain value of the wrong type, such as a text for a `gap` or a `count`, is not checked beforehand.
  > Inferred: it fails when it is set on the object, which is already made. Read from the code, not run.

Some problems only show at recompute: the object is made and its recompute reports the reason (`obj.isValid()`,
`obj.getStatusString()`). Examples are a Drill Hole on a face that is not planar, a cutout on a straight piece whose face
name is wrong, a Folded Bar whose pieces do not fold and an Interlock of `make_interlock` that does not fit its corner.

### Transactions and recompute

The factories open no transaction and, except where a section below says so, do not recompute: the caller owns both.

```python
doc.openTransaction("Frame")  # optional: one Undo step
profiles = make_profile([(sketch, [])], "Square Hollow", "40x3.0")
doc.commitTransaction()
doc.recompute()
```

Recompute before the next factory reads the new objects' shapes (their faces, edges, vertices or length). After a
recompute, Folded Bars, Profile Patterns and the Unfolded Bar of a bent piece have followed the new trims, cutouts and
holes made on their pieces, also
under `freecadcmd` on FreeCAD 1.1.4 ([recompute and observers](features/recompute-and-observers/README.md)).

### Warnings

A factory that has something to tell without failing takes a keyword-only `warnings` list and appends plain
strings to it. Today that is `make_profile`: when a `parent` such as a Body does not accept profiles, and for each point
where a bent piece ends although the path goes on ([below](#profiles-and-catalog-profile_factory)):

```python
notes = []
make_profile([(sketch, [])], "Square Hollow", "40x3.0", parent=body, warnings=notes)
print(notes)  # ['Body (PartDesign::Body) does not accept profiles: ... was placed in ...']
```

## Factories

Signatures are as in the code, without the type hints. Where a factory takes `doc`, it is keyword-only and defaults
to the active document.

### Profiles and catalog (`profile_factory`)

```python
find_profiles(family=None, query=None) -> list[dict]
make_profile(edges, family, size=None, *, material=None, dims=None, alignment=("Center", "Center"),
             offset_x=0.0, offset_y=0.0, rotation=0.0, mirror_h=False, mirror_v=False, make_fillet=None,
             pre_extend=False, parent=None, doc=None, warnings=None, one_piece=True, bend_k_factor=0.5) -> list
```

- `find_profiles` lists the catalog sizes, one dict per library, family and size: `material` (the library name, as the
  Library Manager lists it), `family`, `canonical_family`, `size`, `fillet` and `dims` (`width`, `height`, `thickness`, `flange_thickness`,
  `radius1`, `radius2`, `lip_length` in mm, `weight` in kg/m). `family` is an exact catalog family; `query` keeps the
  sizes whose size or family name contains it, ignoring case.
- `make_profile` makes one Profile per edge, or one bent piece per tangent chain with an arc (see below), and returns
  them in input order. `edges` is a list of
  `(object, ["Edge1", ...])`; an empty list stands for every edge of a sketch, wire, `Part::Line` or parametric
  line. Every edge must be straight or an open circular arc, which gives a bent profile (`Length` is its developed
  length on the axis through the section's centroid, `BendRadius` and `BendAngle` its bend; `bend_k_factor` corrects the
  length to cut of its bends for the stretch of the metal, and 0.5 is that axis; a value that is not a number raises
  `ValueError`); another curve (a whole
  circle, an ellipse, a spline) raises `ValueError` naming it, also when it comes from an empty list. Without `dims`, `family` and `size` are catalog names and `material` picks the library (by default the first
  one holding them). With `dims`, the catalog is not read: `family` is a section family and `dims` holds the
  dimensions it needs. `alignment` is `(x, y)` with `"Left"`/`"Center"`/`"Right"` and `"Bottom"`/`"Center"`/`"Top"`
  (or 0, 1, 2). Each profile goes beside its path, or into `parent` (a Part or group). Custom sections from a library
  still need the Create Profiles panel.
- Edges of one object joined tangent to each other, with at least one arc among them, make **one bent piece**: one
  Profile whose `Target` lists its edges from end A to end B, in the place of the first of them. `Length` is its
  developed length, the straights included (with bevels, the longest side of the bar before it is bent; `ProfileLength`
  stays the developed length), and `BendRadii` (mm) and `BendAngles` (degrees) list its bends from end A
  to end B, one value per bend: consecutive arcs of the same radius, sense and plane are one (a profile on a single arc has `BendRadius` and `BendAngle` instead). End A is the end of the path with the
  greatest x, then y, then z, whatever the order and the sense of the edges. `one_piece=False` makes one Profile per
  edge instead: the straights and the bends, to weld. A chain of straight edges always gives one Profile per edge.
- Edges join within 0.01 mm and 0.05 degrees, which takes a DXF of four decimals (one of three may leave
  short or tight edges apart); the solid takes the rounding up. A bent piece ends at a sharp corner, at a point where more than one edge continues it tangent, and where edges
  nearly meet (up to 1 mm apart) or are nearly tangent (up to 1 degree) past those limits; each such point goes to
  `warnings`. A closed path is one piece with its joint in the middle of its longest straight edge, or between
  two arcs without one; `pre_extend` does not extend it.
- The section of a bent profile, on one arc or on several edges, lies on its bending plane (that of its first bend from
  end A) whatever the tilt of the sketch and always on the same side of it: `offset_x` moves it in that plane and `offset_y` along the axis of the bend,
  and `rotation` turns it from there. `BendRoll` tells how far that is from the upright section a straight profile has;
  with `one_piece=False` each piece has the section the one bent piece has there, so the ends match at the joints and
  the lengths add up to the same total; `BendEdge` lists the edges of that path. A piece not joined to a bend of it
  is a profile on its own until it is joined again, and the Report view says so; retargeted to another path, for good. An expression of your own on `AttachmentOffset` is kept, with a warning when it
  leaves the section off that plane.
- The recompute of a bent profile fails, naming it and the cause, and leaves its shape, length and weight as they were,
  when the section reaches the axis of a bend, `BendKFactor` leaves nothing of a bend to cut, the path crosses or
  overlaps itself, the path is broken or gone or a
  closed one is opened, `MapPathParameter` is changed, or `AttachmentOffset` moves the piece along its path; also when a
  bevel is set at an end that finishes in a bend, at one whose straight run (`OffsetA`/`OffsetB` included) is shorter
  than the cut, or on a closed path. Other bevels are cut as on a straight profile along that run. Legs that
  only touch are valid. The two ends of a loop with one sharp corner may overlap at that corner. The text for a section
  that reaches the axis gives the radius and the reach of the section, and is in the language of FreeCAD.
- End Miter takes a piece bent over several edges, as the body and as a boundary, at its ends that finish in a straight
  run at least as long as the cut; a boundary that meets both ends is given once. It is mitered at the closest ends,
  and at the other ones only when they are as close, or within half the diagonal of the smaller section. It refuses an
  end in a bend or on a shorter run, a closed path, a loop with itself, a profile over one arc, a Link to a bent piece
  and one with holes or cutouts.
- Extend / Cut takes the same pieces as the body, cut or extended at one of those ends up to its target, and
  refuses the same ends and pieces; a cut that takes off all of the straight run is refused too. The end that moves is
  the nearest to the target plane measured along its own straight run; of two as near, the one nearest the target, then
  end A. Against a face of a bent target, the end nearest that face goes first. `KeepEnd` is `"Start"` for end A and `"End"` for end B: it chooses while the plane crosses the lines of both
  ends, or when the other end can end on the plane too (both legs of a U against one target: one trim over the other,
  `"End"` and `"Start"`). `make_extend_cut_profile` sets it to hold the end it cuts, unless the body or the target changed since the
  last recompute, or that end is in a bend: `KeepEnd` is then `"Auto"`, and the recompute chooses. The end it keeps is never cut: when the other one cannot end on the target, as when the target
  is turned along it, the trim is in error and keeps its last shape. `Length` is the longest side of the bar before it is bent. A trim over another cut of the same
  end leaves what both leave; one that goes past the end of the path extends the end whole, without its bevel, its
  negative offset and the trims that stop outside the path. What a trim under it cut into the piece is not given back:
  an Extend / Cut, or an End Miter that extends, stopped by it before its target is in error, "<profile>: the cut at end
  A does not reach its target: <trim>, made before it, left that end shorter: change or delete it", and keeps its last
  shape. An End Miter over a square cut goes on from where that cut left the end, as on a straight piece.
- `make_drill_hole`, `make_cutout_sketch` and `make_extruded_cutout` take a bent piece, over one arc or several edges,
  on its flat faces: the sides of a straight run and the flat sides of a bend (see [Holes and cutouts](#holes-and-cutouts)).
- The target of an Extend / Cut may be a flat face of a straight run of a piece bent over several edges:
  `(object, "Face3")`. The whole piece, a face of a bend and an end raise `ValueError`: "... is a bent piece: pick a flat
  face of one of its straight runs, not the whole piece, a bend or an end." Of a bent body the end nearest that face
  moves. The face is told by its run and its side, not by its name. Once the edges of the path or the section change so
  that it cannot be told, or the piece is detached from its path, the trim is in error, "...: the face this cut ends on
  cannot be told since the piece changed: edit the cut and pick the face again.", and keeps its last shape: set
  `TrimmingBoundary` to the face again.
- Notch and the Interlocks refuse a bent piece for now, over one arc or several edges, as a body or as a target, and
  Extend / Cut refuses as the target one over a single arc, one with holes or cutouts and a Link to one: "... is a bent
  piece: this tool does not follow its bends yet." A piece made with them on a straight profile is in error with that message once the profile is bent.
  Fingers at a folded corner (`make_interlock`) do work next to the bend of a bent piece.
  Profile Pattern between faces refuses a piece over several edges, and moves one on an arc only
  along the axis of its bend. The straight pieces made with `one_piece=False` take every tool.

```python
from freecad.maxproframe.profile_factory import find_profiles, make_profile

sizes = find_profiles("Square Hollow", query="40x")
profiles = make_profile([(sketch, ["Edge1", "Edge3"])], "Square Hollow", "40x3.0", alignment=("Center", "Bottom"))
flat = make_profile([("Sketch", [])], "Flat Sections", dims={"width": 50, "height": 5})
```

### Cuts: End Miter, Notch, Extend / Cut

```python
create_end_miter_tool.make_end_miter_profile(trimmed_body=None, trimming_boundary=None, extend=True, gap=0.0, *, end=None, doc=None)
create_notch_tool.make_notch_profile(body, target, gap=0.0, *, doc=None)
create_extend_cut_tool.make_extend_cut_profile(body, target, gap=0.0, *, doc=None)
create_extend_cut_tool.make_target_joint(body, target, joint, *, doc=None)
```

- The body is the piece to cut: a profile, or a trim, cutout or hole made from one. The new trim is now the piece:
  later cuts, holes and the BOM take it.
- `make_end_miter_profile` miters the body against every piece in `trimming_boundary`: each an object, or
  `(object, sub)` with `""` for the whole piece, a face name, a list of them or a path. At a frame corner, give it
  the two neighbours. Its Name is `<body>_Mt`. A piece that meets the body at both of its ends is mitered at both;
  `end="Start"` or `end="End"` cuts only that end of the path of the body (for a bent piece, end A or end B). The
  miter of the other piece has its own `end`.
- `make_notch_profile` fits the body around the whole `target` profile, `gap` mm all around.
- `make_extend_cut_profile` extends or cuts the body up to `target`: `(object, "Face3")` for a face, or
  `(object, ())` for the whole profile. `KeepEnd` (`"Start"`, `"End"`) then keeps that side of a target that crosses
  a straight body, up to the face that looks at it. With `"Auto"`, near the middle, a cut that would leave the body
  going through the target is in error at the recompute and asks for the side. So is one to a whole target that the axis
  of the body enters by a hole or a cutout: give the face to end on.
- An Extend / Cut made on a bent piece is in error once its path is straight, and once it is bent again, as is one made
  on a straight piece that is bent later, until `KeepEnd` is set (also to the value it has) or its panel is accepted, with
  its body out of error: of two trims that ask, answer the lower one and recompute first:
  `KeepEnd` names an end of the path as it runs. `"Auto"` set on a bent piece works the side out at each recompute, so it may
  go to the other leg when the target moves: set `"Start"` or `"End"` to hold one. After a line is drawn again from its other
  end, or a wire reversed, check the piece: nothing is told then.
- `make_target_joint` makes any of the three, `joint` being `"Notch"`, `"End Miter"` or `"Extend Cut"`, with the
  `target` form of `make_extend_cut_profile`. The Notch and Extend / Cut Names are `<body>_Tr`.

```python
from freecad.maxproframe.create_end_miter_tool import make_end_miter_profile
from freecad.maxproframe.create_extend_cut_tool import make_extend_cut_profile, make_target_joint
from freecad.maxproframe.create_notch_tool import make_notch_profile

miter = make_end_miter_profile("Profile_000", ["Profile_003", "Profile_001"], gap=0.5)
notch = make_notch_profile("Profile_004", "Profile_000", 1.0)
cut = make_extend_cut_profile("Profile_005", ("Profile_001", "Face3"))
joint = make_target_joint("Profile_006", ("Profile_001", ()), "End Miter")
```

### Holes and cutouts

```python
drill_hole.make_drill_hole(selected_face, vertex, *, doc=None)
create_extruded_cutout_tool.make_cutout_sketch(obj, face, *, point=None)
create_extruded_cutout_tool.make_extruded_cutout(sketch, selected_face, *, point=None)
```

- `make_drill_hole` places a hole on a planar face, `(object, "Face3")`, from `vertex`, a vertex of the same object
  on the plane of that face. Set its `Diameter`, `OffsetAlong` and `OffsetAcross` (mm) afterwards. On a straight piece a
  curved face or an end is not refused: the hole is in error at the recompute. It takes no Folded Bar: drill the piece the
  bar folds.
  On a bent piece the face is a side of a straight run or a flat side of a bend, and the vertex one in that run; the
  offsets and the pattern along a bend are measured on the axis through the section's centroid. A curved face or an end
  raises `ValueError`, and a hole past the end of its run is in error at the recompute.
  A hole that cuts nothing, or a pattern in which none cuts, is in error at the recompute; when only some cut nothing it
  is valid and its `ReferenceWarning` says which.
- `make_cutout_sketch` makes a sketch on `face` of `obj`, holding the face outline as construction geometry. Draw the
  closed wires to cut in it, then `make_extruded_cutout(sketch, (obj, "Face3"))` cuts them. On a bent piece the sketch
  is parallel to a flat side of a straight run or of a bend, and is cut straight in; its pattern goes along the run the
  sketch is in, and turns with a bend. A curved face or an end raises `ValueError`; a copy past the end of its run, and
  a sketch that cuts nothing, are in error at the recompute.
  On a straight piece a cutout whose sketch, or some copies of whose pattern, cut nothing is valid and its
  `CutoutWarning` says which; it is `""` when they all cut.
- A hole or cutout on a bent piece is in error once its path has other straights and bends. Check its face, then place
  it there: `hole.ReferenceName = ""`, or `extruded_cutout.write_runs(cutout, "")`.
- For the two cutout functions, a face of a Folded Bar stands for the face of the tube under the global `point=`, and
  the bar folds the cut at the next recompute. A point on a bend is refused.

```python
import FreeCAD as App
import Part

from freecad.maxproframe.create_extruded_cutout_tool import make_cutout_sketch, make_extruded_cutout
from freecad.maxproframe.drill_hole import make_drill_hole

hole = make_drill_hole(("Profile_000_Mt", "Face3"), "Vertex5")
hole.Diameter, hole.OffsetAlong, hole.OffsetAcross = 8.0, 30.0, 20.0

sketch = make_cutout_sketch(bar, "Face12", point=App.Vector(250, 0, 20))
sketch.addGeometry(Part.Circle(App.Vector(0, 0, 0), App.Vector(0, 0, 1), 6))
cutout = make_extruded_cutout(sketch, (bar, "Face12"), point=App.Vector(250, 0, 20))
```

### Folded Bars and interlocks

```python
folded_bar.make_folded_bar(selection, corners, open_corner=None, open_settings=None, *, doc=None)
folded_bar.make_unfolded_bar(folded_bar, *, doc=None)
folded_corner.make_folded_corner(container_of, piece_a, piece_b, settings, open_corner=False, *, doc=None)
interlock.make_interlock(bar, piece_a, piece_b, *, doc=None, **values)
tab_interlock.make_tab_interlock(crossbar_piece, crossbar_sub, rail_piece, rail_sub, crossbar_point=None,
                                 rail_point=None, *, doc=None, **settings)
miter_finger_interlock.make_miter_fingers(first, second, *, doc=None, **settings)
```

- `make_folded_bar` folds the tube pieces of `selection` (the first one starts the bar). `corners` is one
  `unfolded_geometry.CornerSettings` for every corner, or one per corner in chain order; `open_corner` is the pair
  where a closed frame opens; two pieces that meet at both corners open at one or the other by their order in
  `selection`. It makes a Folded Corner per corner and **recomputes the document**. Pieces that do not fold
  do not raise: the bar is made without corners and is in error with the reason, so check `bar.isValid()`.
  A piece may be bent, over one arc or several edges: it folds at its straight ends. A hole or cutout on a bend
  that has no one place on the straight bar or reaches a fold, a Stepped open corner in a closed frame with a bent piece
  (`open_settings`, by default the settings of the first corner) or too little straight between a fold and a bend leave the
  bar in error.
- `make_unfolded_bar` makes the straight development of a bar, from X = 0 along +X, and **recomputes the document**. It also
  takes a bent piece in no Folded Bar, with all its trims, holes and cutouts; recompute it before. A bent piece in error, or
  with a cut that has no place on the straight bar, raises `ValueError` with the reason and makes nothing.
- `make_folded_corner` makes one corner of a bar; `make_folded_bar` already calls it for each corner.
- `make_interlock` adds fingers at a folded corner of a Folded Bar, between `piece_a` and `piece_b`, with its properties by
  name (`Count=5`, `Tip="Chamfer"`, `Clearance=0.4`). An unknown property, `Tip` or `Kind` raises `ValueError` and leaves the
  document as it was. It does not check the corner nor the fit: two pieces that meet at no folded corner of the bar, a second
  Interlock on a corner or fingers that do not fit put the bar in error at the recompute, which also folds the fingers into
  it. For tabs use `make_tab_interlock`: with `Kind="Tabs"` this one makes an Interlock without tabs, which the bar ignores.
- `make_tab_interlock` makes tabs on the wall `crossbar_sub` of the crossbar and slots in the face `rail_sub` of the
  rail, at a T joint; `make_miter_fingers` makes fingers at a corner of two End Miters, each face given as
  `(piece, "Face3")` or `(piece, "Face3", point)`. Settings by name (`interlock.TAB_PROPERTIES`,
  `interlock.FINGER_PROPERTIES`). Both check the whole joint before they make anything. Recompute afterwards.

```python
from freecad.maxproframe.folded_bar import make_folded_bar, make_unfolded_bar
from freecad.maxproframe.interlock import make_interlock
from freecad.maxproframe.miter_finger_interlock import make_miter_fingers
from freecad.maxproframe.tab_interlock import make_tab_interlock
from freecad.maxproframe.unfolded_geometry import CornerSettings

bar = make_folded_bar(["Profile_000", "Profile_001", "Profile_002"], CornerSettings(outer_radius=8.0))
flat = make_unfolded_bar(bar)
fingers = make_interlock(bar, "Profile_000", "Profile_001", Count=3)
tabs = make_tab_interlock("Crossbar", "Face2", "Rail", "Face4", Count=2)
corner = make_miter_fingers(("Profile_000_Mt", "Face7"), ("Profile_001_Mt", "Face9"), Count=3)
```

### Patterns, links and lines

```python
profile_pattern.make_profile_pattern(piece, edge, mode="Count and pitch", count=1, pitch=100.0,
                                     sense="Edge sense", faces=(), *, doc=None)
create_link.makeLink(source, *, doc=None)
parametric_line.make_line_from_vertex(vertex, direction, length, custom=None, recompute=True, plane=None,
                                      angle=None, *, doc=None)
parametric_line.make_line_between_vertices(vertex1, vertex2, *, doc=None)
```

- `make_profile_pattern` copies `piece` along the straight `edge` (`(object, "Edge3")`) as `App::Link`s, made at
  the next recompute. `mode` is `"Count and pitch"` (`count` copies `pitch` mm apart, `sense` `"Edge sense"`,
  `"Inverted"` or `"Symmetric"`) or `"Between faces"` (`count` pieces, the original included, with equal gaps between the two
  `faces`: it makes `count - 1` copies and moves the original next to the first face). A profile on one arc moves between
  faces only along the axis of its bend. The pattern
  goes in the document of the piece; a piece object from another document than `doc` is refused.
- `makeLink` makes an attachable MaxProFrame Link to `source`, labelled `<label>_Link`, and **recomputes `doc`**.
- `make_line_from_vertex` draws a parametric line from `(object, "Vertex1")`, `length` mm along `direction`: `"+X"`
  ... `"-Z"`, `"Custom"` (the global vector `custom`) or `"Angle"` (`angle` degrees in the global `plane` `"XY"`,
  `"XZ"` or `"YZ"`). It recomputes `doc` unless `recompute=False`.
- `make_line_between_vertices` joins two vertices, follows them when they move, and **recomputes `doc`**.

```python
from freecad.maxproframe.create_link import makeLink
from freecad.maxproframe.parametric_line import make_line_between_vertices, make_line_from_vertex
from freecad.maxproframe.profile_pattern import make_profile_pattern

pattern = make_profile_pattern("Profile_004_Tr", ("Outline", "Edge1"), count=4, pitch=150.0)
link = makeLink("Frame")
post = make_line_from_vertex(("Outline", "Vertex1"), "+Z", 750.0, recompute=False)
brace = make_line_between_vertices(("Outline", "Vertex1"), ("Outline", "Vertex3"))
```

### Piece IDs, BOM and cut list

```python
populate_ids.populate_ids(sel_profiles, sel_links, doc_profiles, doc_links, numbering_type, allow_duplicated,
                          group_ids_for_identical, include_part_count_in_pid, keep_existing, numbering_scheme,
                          start_number="1", start_letter="A", profiles_prefix="", links_prefix="", *, doc=None) -> None
populate_ids.reset_ids(profiles, links, *, doc=None) -> list[tuple[obj, str]]
create_bom.make_bom_from_objects(objects, *, name=None, full_parent_path=False, include_links=False, group=False,
                                 cut_list=False, stock_length=6000.0, kerf=1.0, bom_spreadsheet=None,
                                 cutlist_spreadsheet=None, doc=None,
                                 user_units=False) -> tuple[sheet, sheet | None]
create_bom.make_bom(profiles_data, links_data, bom_name="BOM", spreadsheet=None, *, doc=None, user_units=False) -> sheet
create_bom.make_cut_list(sorted_stocks, cutlist_name="CutList", spreadsheet=None, *, doc=None,
                         user_units=False) -> sheet
```

- `populate_ids` writes the `PID` of the given pieces and links, as Populate IDs does. Expand groups and Parts first
  with `_utils.get_profiles_and_links_from_object`; `doc_profiles`/`doc_links` are the pieces and links whose IDs
  are taken already (`_utils.get_profiles_and_links_from_document`). `numbering_type` is a key of
  `populate_ids.NUMBERING_MODES` (`"all_numbers"`, `"all_letters"`, ...), `numbering_scheme` one of
  `NUMBERING_SCHEMES` (`"fill_selection"`, `"fill_document"`, `"continue_document"`, `"start_at"`). A prefix that
  would read back as part of the ID (`"P"` before letters, a digit or `" x"` before numbers) and, with `"start_at"`,
  a start value that is not a whole number from 1 or letters A-Z are refused with `ValueError`.
- `reset_ids` clears the IDs, as Reset IDs does, and returns each object changed with the ID it had.
- `make_bom_from_objects` writes the BOM of pieces, links, groups, Parts or fusions, as Create BOM does, and with
  `cut_list=True` the cut list in `stock_length` bars with `kerf`. The BOM sheet is `name` (by default
  `<label>_BOM` for one object, else `BOM`), the cut list `<name>_CutList`; `bom_spreadsheet` and
  `cutlist_spreadsheet` take existing sheets, whose list is replaced from A1; what the user added beside or below
  stays. A sheet where something of the user could be lost (a changed list, content or merged cells where the new list
  goes, cells but no record of a MaxProFrame list) is left as it is and its list goes to a new sheet, with a warning in
  the Report view. It returns both sheets as written: use them, they may not be the ones you passed. One sheet given for
  both lists is refused with `ValueError` before anything is written, and so is, with `cut_list=True`, a piece that with
  its kerf is longer than `stock_length` (`best_fit.PieceTooLong`, a `ValueError`).
- The lists are in mm and kg whatever unit the user chose in FreeCAD. With `user_units=True`, as Create BOM does, they
  are in the unit of the user, named in the titles: `Length (in)`, `ApproxWeight (lb)`. `stock_length` and `kerf` are
  always in mm.
- `make_bom` and `make_cut_list` are the lower-level writers it uses (rows of `create_bom.traverse_assembly`, bars of
  `best_fit.best_fit_decreasing`); each returns the sheet it wrote, by the same rule.
- With a bent piece among the rows, the BOM gets a **Bends** column (O) and the cut list too (I), after the others:
  `R100.0 90.0° / R200.0 45.0°`, the radius on the neutral axis (mm) and the angle of each bend from end A. Without
  bent pieces the sheets do not have it. Bent pieces share a row, and an ID with `group_ids_for_identical`, only when
  `populate_ids.same_bends` holds for their `populate_ids.bent_shape`; a piece moved, rotated or turned end for end
  is the same piece, its mirror image is not unless it is the piece turned over. With cutouts or drill holes, an ID
  needs the same finished solid too, not mirrored either. Folded Bars share a row or an ID only when their faces and
  their developed length are the same, never mirrored; one with bent pieces fills **Bends** with theirs. A piece in
  error is listed, and named once with its error in a
  console warning; so is a piece that was not recomputed, as `make_profile` leaves it: call `doc.recompute()` before the
  lists and the IDs. A link whose object or file is gone is named too, and listed with `include_links=True`.

```python
from freecad.maxproframe._utils import get_profiles_and_links_from_document
from freecad.maxproframe.create_bom import make_bom_from_objects
from freecad.maxproframe.populate_ids import populate_ids, reset_ids

pieces, links = get_profiles_and_links_from_document(doc=doc)
populate_ids(
    pieces, links, pieces, links,
    numbering_type="all_numbers", allow_duplicated=False, group_ids_for_identical=True,
    include_part_count_in_pid=False, keep_existing=False, numbering_scheme="fill_document",
)
bom, cut_list = make_bom_from_objects(["Frame"], cut_list=True, stock_length=6000.0, kerf=2.0)
cleared = reset_ids(pieces, links)
```

### Repair a project saved without MaxProFrame

```python
proxy_restore.restore_proxies(doc) -> (repaired, left)
```

Gives the pieces of `doc` that were saved while MaxProFrame was not loaded, with a null `Proxy`, their proxies back.
`repaired` lists them; `left` lists those that look like MaxProFrame's but match no single kind, which stay as they were.
It opens no transaction, and does not recompute, touch the pieces or save: touch them yourself, because their path or
target may have changed while nothing followed it. With the workbench active the GUI does all but the recompute and the
save by itself ([project repair](features/recompute-and-observers/flows.md#a-project-saved-without-the-workbench-is-repaired)).

```python
from freecad.maxproframe.proxy_restore import restore_proxies

repaired, left = restore_proxies(doc)
for piece in repaired:
    piece.touch()
doc.recompute()
```

### Recompute MaxProFrame objects

```python
_utils.recompute_frame_objects(*, doc=None) -> list
```

Recomputes the profiles, trims and cutouts of `doc`, each after the frame objects it is made from, as the
**Recompute MaxProFrame objects** command does, and returns them in the order they were recomputed (a piece once
per piece made from it). It does not recompute the document: Folded Bars, patterns and other objects are left as
they are, so prefer `doc.recompute()` in scripts.

```python
from freecad.maxproframe._utils import recompute_frame_objects

recomputed = recompute_frame_objects(doc=doc)
```

## describe()

```python
describe.describe(obj, subelement=None, *, doc=None) -> dict
```

`describe` tells what an object is in frame terms, as plain JSON data (str, float, int, bool, None, lists and dicts).
It changes nothing in the document. Numbers are rounded to 6 decimals.

Every object gives:

| Key | Value |
|---|---|
| `name`, `label` | The object's Name and Label. |
| `type` | `"Profile"`, `"EndMiter"`, `"Notch"`, `"ExtendCut"`, `"ExtrudedCutout"`, `"DrillHole"`, `"FoldedBar"`, `"Link"`, ... else the FreeCAD TypeId. |
| `frame`, `units` | `"global"`, and `{"length": "mm", "angle": "deg"}`. |
| `bound_box` | `{"min": [x, y, z], "max": [x, y, z]}` in global coordinates, or None without a shape. |
| `linked` | A Link only: the reference of the object it links. |

A piece (a Profile, or a trim, cutout or hole made from one) adds:

| Key | Value |
|---|---|
| `family`, `section_family`, `size`, `material`, `width`, `height` | The section; `family` is the catalog family as `make_profile` takes it. |
| `length` | The cut length the cut list gives. |
| `bend_k_factor` | The K-factor of a bent piece, only when it is not 0.5. It is in `length` already. |
| `profile`, `base`, `derived` | References: the profile under the piece, the piece it is made from (None for a Profile), the pieces made from it. |
| `axes` | Global unit vectors of the section: `x` across the width, `y` across the height, `z` along the axis from end A to end B. |
| `start`, `end` | The points of the path line level with ends A and B. |
| `path` | The path edge (reference with `sub`), its `length`, and `points` `{"A": [...], "B": [...]}`. |
| `ends` | `{"A": [...], "B": [...]}`: the treatments of each end, from the profile up: `bevel` (`angle_y`, `angle_x`), `miter` (`boundary`, `angle` from a square cut, `gap`, `extend`), `extend_cut` (`boundary`, `angle`, `gap`), `notch` (`boundary`, `gap`), each with `by`, the object making it. |
| `unresolved_treatments` | Treatments whose end cannot be read, and boundaries a Notch or an Extend / Cut does not use (it cuts against its first one only), each with a `reason`. Empty on a well-formed frame. |
| `cutouts`, `holes` | `{by, type, face, sketch, cut_type}` and `{by, face, vertex, diameter, count, cut_type}`. On a bent piece each one also has `run` and `distance` (below). |
| `reason` | Why fields are None (no profile under the piece, no shape yet: recompute; a bent piece has no one straight axis: its `axes`, `start`, `end` and `path` are None, and its `ends` hold its bevels, miters and Extend / Cuts). |

**End A** is the end the cut list and the `BevelACut` properties call A: the lower position along the piece's axis
(`axes.z` runs from A to B). It is not necessarily the first vertex of the path edge: `path.points` tells which path
point is at A. The `CuttingAngleA`/`CuttingAngleB` properties of a piece hold the cut angles of ends A and B.

With `subelement` (`"Face2"`, `"Edge5"`, `"Vertex1"`, or a path such as `"Profile.Face2"` on a Part or Link), the result adds
`subelement`: its `sub`, `type` (`"Face"`, `"Edge"` or `"Vertex"`), `center` (global) and, on a piece, `owner` and
`nearest_end` (`"A"` or `"B"`). A face adds:

| Key | Value |
|---|---|
| `role` | `"end"`: a face looking along the axis that reaches end A or B (given in `end`). `"side"`: a face of the profile along the axis. `"cut"`: a flat face a cut made inside the piece, such as a wall of a slot or a cutout. None: a curved face across the axis, such as a round hole. |
| `end` | `"A"` or `"B"` for an end face, else None. |
| `side` | Where a side or cut face looks: its outward normal, `"left"`, `"right"`, `"bottom"` or `"top"`. |
| `layer` | `"outer"` on the outline of the section, `"inner"` on the other faces of the profile. |
| `wall` | The wall of a rectangular section the face belongs to. The inner face of the top wall of a tube looks to the `"bottom"` side, and its wall is `"top"`. None for end faces and round, open or custom sections. |
| `reason` | Why one of them is None. |

An edge or a vertex adds `faces` (each face it bounds, with its `sub` in the same form as the given one and the
fields above), `end` (the end of its end faces, if one), `sides` and `walls`.

On a **bent piece** the face, edge or vertex is told in the straight or bend it is in, laid out as a straight bar: the
section is carried along the path without turning, so all of the above means the same. The curved outer and inner faces
of a bend have the `side`, `layer` and `wall` of the side of the section they are bent from; a rounded edge, a pipe or a
round hole has the same None values and `reason` as on a straight piece. `nearest_end` goes by the length on the neutral
axis, and a closed piece has no ends: its `end` and `nearest_end` are None. An element of a bent piece adds two keys
that a straight piece does not have:

| Key | Value |
|---|---|
| `run` | `{"index": 1, "kind": "bend"}`: the straight or bend it is in, in order from end A (0), and its `kind`, `"straight"` or `"bend"`. None for an element over several of them (a face of a trimmed piece may be), or where two of them meet. |
| `distance` | mm from end A to its center, on the neutral axis. End A is that of the piece with `OffsetA`, before its bevels, miters and trims: past it, the distance is negative. None for an element over several straights or bends, and all around a bend of a whole turn. |

In each of the `holes` and `cutouts` of a bent piece they are those of the point the pattern of the hole is measured from
(its first hole at the point) and of the middle of the outlines of the sketch of the cutout, not of the copies of a
pattern. Both are None when they cannot be told: an object in error or not recomputed, or a sketch with outlines in several
straights or bends. The elements of a piece in error, without its path, or with something it is made from changed and not
recomputed, are all None, with a `reason`.

References round-trip: give `(ref["name"], ref["sub"])` from any reference in the result back to a factory, or
`ref["name"]` alone where it takes an object.

```python
from freecad.maxproframe.create_extend_cut_tool import make_extend_cut_profile
from freecad.maxproframe.describe import describe

info = describe("Profile_001_Mt", "Face3")
face = info["subelement"]
if face["role"] == "side" and face["layer"] == "outer":
    make_extend_cut_profile("Profile_005", (face["owner"]["name"], face["sub"]))
```

## Worked example

A 600 x 400 mm rectangular frame of 40 x 40 x 3 square tube, mitered at its four corners, with its BOM and cut list.
Save it as `frame.py` and run `freecadcmd frame.py`. The native test suite runs this block as it is
(`tests/test_scripting_doc.py`); CI skips that suite for a change to Markdown files only
([CI](ci.md#change-detection-and-diff-logic)).

```python
import FreeCAD as App
import Part

from freecad.maxproframe.create_bom import make_bom_from_objects
from freecad.maxproframe.create_end_miter_tool import make_end_miter_profile
from freecad.maxproframe.describe import describe
from freecad.maxproframe.profile_factory import find_profiles, make_profile

doc = App.newDocument("Frame")

# The path: a 600 x 400 rectangle. Its edges are Edge1..Edge4: bottom, right, top, left.
sketch = doc.addObject("Sketcher::SketchObject", "Outline")
corners = [App.Vector(0, 0, 0), App.Vector(600, 0, 0), App.Vector(600, 400, 0), App.Vector(0, 400, 0)]
for i in range(4):
    sketch.addGeometry(Part.LineSegment(corners[i], corners[(i + 1) % 4]))
doc.recompute()

# The section: read the size names from the catalog instead of guessing them.
print("Sizes:", [entry["size"] for entry in find_profiles("Square Hollow", query="40x3")])

# One profile per edge, in edge order: profiles[0] is on Edge1.
profiles = make_profile([(sketch, [])], "Square Hollow", "40x3.0")
doc.recompute()

# One End Miter per profile, against the two profiles it meets at its corners.
miters = []
for i, profile in enumerate(profiles):
    neighbours = [profiles[i - 1], profiles[(i + 1) % 4]]
    miters.append(make_end_miter_profile(profile, neighbours))
doc.recompute()

# Check: each piece has one 45 degree miter at each end.
for miter in miters:
    info = describe(miter)
    angles = {end: [cut["angle"] for cut in info["ends"][end]] for end in "AB"}
    print(info["label"], info["length"], "mm", angles)

# The BOM and the cut list of the four mitered pieces, in 6 m bars.
bom, cut_list = make_bom_from_objects(miters, name="Frame_BOM", cut_list=True, stock_length=6000.0)
doc.recompute()
print("Sheets:", bom.Name, cut_list.Name)
```

It prints two pieces of 640 mm and two of 440 mm, each with one 45 degree miter at end A and one at end B, and the
sheets `Frame_BOM` and `Frame_BOM_CutList`. Add `doc.saveAs("/path/to/frame.FCStd")` to keep the document.

## Agents (MaxFCAgent)

[MaxFCAgent](https://github.com/sclMAX/MaxFCAgent) drives FreeCAD for AI agents through workbench adapters.
`freecad/maxproframe/agent_tools.py` is MaxProFrame's adapter: it implements
[AGENT_API v1](https://github.com/sclMAX/MaxFCAgent/blob/main/docs/adr/0001-agent-api-v1.md) (`AGENT_API = 1`). It
imports nothing heavy until a tool runs, never imports MaxFCAgent or the GUI, and only translates JSON params into
calls of the factories above. A param left out takes the default of its factory.

| Tool | Factory |
|---|---|
| `maxproframe.find_profiles` | `find_profiles`, capped by `limit` (default 50): `{profiles, total, truncated}`; without a filter, the families with their size counts. |
| `maxproframe.make_profile` | `make_profile`, with `edges` as `{name, sub}` references and `alignment` as `{x, y}`. |
| `maxproframe.end_miter` | `make_end_miter_profile`. |
| `maxproframe.notch` | `make_notch_profile`. |
| `maxproframe.extend_cut` | `make_extend_cut_profile`, with `target` as a `{name, sub}` reference. |
| `maxproframe.make_bom` | `make_bom_from_objects`, plus the rows of each sheet as written. |

The module-level `describe` hook is `describe()`: MaxFCAgent's own `describe` tool hands MaxProFrame objects to it.
The skill for agents, with the frame workflow and a worked example in tool calls, is
[`freecad/maxproframe/agent/skill.md`](../freecad/maxproframe/agent/skill.md) (`SKILL`).

The core calls `fn(**params)`, adding `doc=` and `warnings=` only to functions that take them, so `document`, `doc`
and `warnings` are reserved names that no tool input uses. The core owns the transaction (one Undo step per call or
batch) and recomputes after each mutating tool; the adapter does neither. A `ValueError` becomes the agent's
`invalid_params`, any other exception `execution_error`.
