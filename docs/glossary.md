---
title: Glossary
owner: sclMAX
sources:
  - freecad/maxproframe/**
  - ci/targets.json
  - .github/workflows/**
  - tools/build_release_branch.py
verified: 0e7f30c
status: current
---

# Glossary

This is the one place where MaxProFrame's terms are defined. Other documents link here instead of repeating a
definition. Each entry gives the meaning in plain English, the code that defines it, and a link to the document that
covers it in depth. Code paths are relative to the repository root. Terms that mean different things in different
areas (*Clearance*, *Tip*, *Flip*, *Piece*) have one entry per meaning, and each entry names its area.

## Frame and profiles

### Anchor

The point of the profile section that sits on the path edge: `AnchorX` is `Left`, `Center` or `Right` and `AnchorY`
is `Bottom`, `Center` or `Top`. The panel offers them as nine clickable points. Older values (bool or 0–2) are
converted by `normalize_anchor`. Code: `freecad/maxproframe/profile.py:ANCHOR_X`, `ANCHOR_Y`,
`freecad/maxproframe/_utils.py:normalize_anchor`, `freecad/maxproframe/alignment_widget.py:AlignmentWidget`. See
[profiles data](features/profiles/data.md).

### Catalog family

The family key the user picked in the catalog combo, saved in `CatalogFamily`. It can be a variant such as
`<family> (Fillet)`. It differs from [Family](#family), the geometry the profile draws, which is the catalog family's
[canonical family](#canonical-family). Code: `freecad/maxproframe/profile.py:Profile.set_properties` (adds
`CatalogFamily` when missing), `freecad/maxproframe/library_manager.py:get_canonical_family`. See
[profiles data](features/profiles/data.md#families).

### Container

The nearest folder that holds an object, or else its Part or Body. New trims, cutouts, drill holes, patterns and
copies go into the container of their piece *before* they link to anything, so that a Part does not pull in what they
link. Code: `freecad/maxproframe/ff_tools.py:place_in_container_of`, `nearest_group`. See
[profiles](features/profiles/README.md).

### Custom profile

A profile whose section is a sketch from a [folder library](#folder-library), not a built-in shape. Its `Family` is
`"Custom Profile"` and `CustomProfile` links the section sketch, which is imported once into the document and shared
by every profile of that size. Code: `freecad/maxproframe/profile.py:Profile`,
`freecad/maxproframe/_utils.py:add_custom_profile_link`,
`freecad/maxproframe/section_library.py:get_or_import_section_sketch`. See [custom profiles](custom-profiles.md) and
[profiles data](features/profiles/data.md).

### Family

The geometry family that `Profile.execute` draws, for example `Square Hollow`, `IPE`, `V-Slot` or `Custom Profile`.
Compare [Catalog family](#catalog-family). Code: `freecad/maxproframe/profile.py:Profile.execute`. See
[profiles data](features/profiles/data.md#families).

### Fixed-section family

An aluminium extrusion family (`V-Slot` and the `T-Slot` variants) whose section exists only in its catalog sizes.
Width and height cannot be edited, and a size the code does not draw raises `ValueError`. Code:
`freecad/maxproframe/profile.py:FIXED_SECTION_FAMILIES`, `freecad/maxproframe/extrusions.py`. See
[profiles data](features/profiles/data.md#families).

### FrameForge

The workbench MaxProFrame was forked from. The name survives in some symbols, for example
`freecad/maxproframe/frameforge_exceptions.py:FrameForgeException` and the command
`MaxProFrame_RecomputeFrameForgeObjects`. Documents made with FrameForge open, but their profiles do not recompute
in MaxProFrame (`README.md`, "Coming from FrameForge").

### Path, path edge

The straight edge of a sketch, wire or [parametric line](#parametric-line) that a profile is extruded along. The
profile links it through `Target` (`App::PropertyLinkSubGlobal`). A profile without a path uses `ProfileLength`
instead. Code: `freecad/maxproframe/profile.py:Profile`,
`freecad/maxproframe/create_profiles_tool.py:_is_path_source`. See [profiles flows](features/profiles/flows.md).

### Piece

Any object that ends up as one bar in the shop: a profile, a [trim](#trim), a [cutout](#cutout), a
[drill hole](#drill-hole), an [Interlock piece](#interlock-piece), a [Folded Bar](#folded-bar) or a
[pattern copy](#pattern-copy). The Profile Pattern panel accepts only the first five kinds listed in
`is_piece`. For the pattern's own `Piece` link, see [Piece (Profile Pattern)](#piece-profile-pattern). Code:
`freecad/maxproframe/create_profile_pattern_tool.py:is_piece`, `freecad/maxproframe/_utils.py:is_profile`,
`is_trimmedbody`, `is_extrudedcutout`, `is_foldedbar`. See [output](features/output/README.md#which-objects-count-as-pieces).

### Piece stack

A piece and everything it is built on, down to its profile: each trim links the piece under it through
`TrimmedBody`, each cutout or drill hole through `baseObject`. Code: `freecad/maxproframe/_utils.py:piece_stack`,
`freecad/maxproframe/observers.py:PIECE_LINKS`. See [cutouts and holes](features/cutouts-and-holes/README.md#one-base-class-several-pieces).

### Pre-extend

The *Extend* toggle of the Create Profile panel. When it is on, both ends of the profile are extended past the path
edge by `max(width, height)`: `OffsetA` and `OffsetB` are set to that value. When it is off, both are 0. Code:
`freecad/maxproframe/create_profiles_tool.py:CreateProfileTaskPanel.update_profile`. See
[profiles data](features/profiles/data.md).

### Preview

A profile the Create Profile panel has made but not yet committed. It is drawn green at transparency 80 inside the
open "Add Profile" transaction. OK makes it grey and opaque and commits it, and Cancel aborts it. Code:
`freecad/maxproframe/create_profiles_tool.py:CreateProfileTaskPanel.make_profile`, `_finalize_accept`. See
[profiles states](features/profiles/states.md). Other panels preview their objects in the same way; see
[Auto preview](#auto-preview).

### Profile

A straight structural bar: a section extruded along a [path edge](#path-path-edge) or a manual length. It is a
`Part::FeaturePython` with the `Profile` proxy and an attach extension. Every other feature cuts, joins, patterns or
lists profiles. Duck-typed by `ProfileWidth`, `ProfileHeight` and `ProfileLength`. Code:
`freecad/maxproframe/profile.py:Profile`, `freecad/maxproframe/_utils.py:is_profile`. See
[profiles](features/profiles/README.md).

### Tape length

The `Length` of a piece as it is measured to cut it: its longest straight side along the path direction. A section
with no straight edge along the axis (round tube or bar) keeps its tip-to-tip extent, and a tabs or finger piece runs
to its tips. Code: `freecad/maxproframe/_utils.py:length_along_normal`, `restore_length`. See
[profiles data](features/profiles/data.md).

## Cuts

### Apply and continue

A dialog button that commits what the panel made as its own Undo step and keeps the panel open for the next one.
Extend / Cut (and Notch) keep the new trims as the profiles to cut next. Drill Hole, Interlock and Parametric line
have their own version. Code: `freecad/maxproframe/create_extend_cut_tool.py:ExtendCutTaskPanel.apply_and_continue`,
`freecad/maxproframe/create_drill_hole_tool.py:DrillHoleTaskPanel.apply_and_continue`,
`freecad/maxproframe/parametric_line_panel.py:ParametricLineTaskPanel.apply_and_continue`,
`freecad/maxproframe/create_interlock_tool.py:InterlockTaskPanel`. See [cuts flows](features/cuts/flows.md).

### Cut angle

The angle of each end cut of a piece, stored as text in `CuttingAngleA` (start) and `CuttingAngleB` (end). For the BOM
and the piece table it is read from the finished solid. Code: `freecad/maxproframe/cut_ends.py:cut_ends`,
`freecad/maxproframe/trimmed_profile.py:TrimmedProfile`. See [cuts data](features/cuts/data.md#cut-angles).

### End Miter

A trim type that cuts two profiles meeting at a corner on the plane that bisects the corner. Each profile can be
extended up to that plane (`MiterExtend`). Created as `<Name>_Mt`. Code:
`freecad/maxproframe/trimmed_profile.py:TrimmedProfile._end_miter`,
`freecad/maxproframe/miter_geometry.py:miter_plane`,
`freecad/maxproframe/create_end_miter_tool.py:make_end_miter_profile`. See [cuts](features/cuts/README.md).

### Ends symbol

A mark in the BOM and the piece table that shows how both ends of a piece sit: `\_/` (trapezoid), `/_/`
(parallelogram) or `|_/` (one end square). A piece whose end is not one flat cut gets none. Code:
`freecad/maxproframe/cut_ends.py:TRAPEZOID`, `PARALLELOGRAM`, `ONE_SQUARE`, `cut_ends`. See
[cuts data](features/cuts/data.md#cut-angles).

### Extend / Cut

A trim type (`"Extend Cut"`) that extends or cuts the profile end nearest a target so it ends on the target plane,
with an optional [trim gap](#trim-gap). Created as `<Name>_Tr`. Code:
`freecad/maxproframe/trimmed_profile.py:TrimmedProfile._extend_cut`,
`freecad/maxproframe/create_extend_cut_tool.py:make_target_joint`. See
[cuts states](features/cuts/states.md#extend-cut-target-face).

### Flip side, KeepEnd

`KeepEnd` chooses which piece stays when the target crosses the profile: `Auto`, or the piece that reaches `Start` or
`End`. *Flip side* in the Extend / Cut panel switches it to the other end, or back to `Auto` when that is the piece Auto
keeps. Code: `freecad/maxproframe/trimmed_profile.py:KEEP_ENDS`, `TrimmedProfile.add_keep_end`,
`freecad/maxproframe/create_extend_cut_tool.py:ExtendCutTaskPanel._flip`. See [cuts states](features/cuts/states.md#keepend).

### Lost element

A linked face, edge or vertex that FreeCAD can no longer find after the shape changed. FreeCAD prefixes its name with
`?` (for example `?Face3`). Trims, drill holes, Interlocks and patterns find the element again from the plane or
position they remembered. Code: `freecad/maxproframe/trimmed_profile.py:MISSING_ELEMENT_PREFIX`, `_TARGET_FACES`,
`freecad/maxproframe/drill_hole.py:_resolve_face`, `freecad/maxproframe/profile_pattern.py:find_element`. See
[cuts states](features/cuts/states.md#extend-cut-target-face).

### Miter gap

`MiterGap`: the distance left between the two cut faces of an End Miter. Fingers at an End Miter corner need the
same gap on both miters, and they bridge it. Code: `freecad/maxproframe/trimmed_profile.py:TrimmedProfile`,
`freecad/maxproframe/miter_finger_interlock.py`. See [cuts data](features/cuts/data.md).

### Notch

A trim type in which the target profile, grown all round by the trim gap, splits the profile. The piece that reaches
the far end stays, unless `KeepEnd` says otherwise, so it fits the outline of the target. Code:
`freecad/maxproframe/trimmed_profile.py:TrimmedProfile._notch`,
`freecad/maxproframe/create_notch_tool.py:NotchTaskPanel` (a subclass of `ExtendCutTaskPanel`). See
[cuts](features/cuts/README.md).

### Real stretch

The straight path edge with each end moved to where the piece's shape really ends. It lets End Miter meet members
whose ends an earlier trim moved. Code: `freecad/maxproframe/miter_geometry.py:real_stretch`. See
[cuts](features/cuts/README.md).

### Skipped point

A point where three or more End Miter members meet. It is not mitered, and the panel marks it. Code:
`freecad/maxproframe/miter_joints.py:SkippedPoint`, `find_joints`. See [cuts flows](features/cuts/flows.md).

### Target, TrimmingBoundary

What a trim cuts against: a planar face or a whole profile for Extend / Cut, a profile for Notch, the partner profile
for End Miter. It is stored in `TrimmingBoundary` (`App::PropertyLinkSubList`). The piece being cut is `TrimmedBody`.
Code: `freecad/maxproframe/trimmed_profile.py:TrimmedProfile`. See [cuts data](features/cuts/data.md).

### Trim

A *trimmed profile*: one `Part::FeaturePython` with the `TrimmedProfile` proxy that wraps the piece it cuts and
recomputes when that piece or its target changes. `TrimmedProfileType` is `Notch`, `End Miter` or `Extend Cut`. Code:
`freecad/maxproframe/trimmed_profile.py:TrimmedProfile`, `JOINTS`, `freecad/maxproframe/_utils.py:is_trimmedbody`. See
[cuts states](features/cuts/states.md#trimmedprofiletype).

### Trim gap

`TrimGap`. For Extend / Cut it is the distance left between the profile end and the target plane. For a Notch it is
the clearance left all round the target profile. Code: `freecad/maxproframe/trimmed_profile.py:TrimmedProfile`. See
[cuts data](features/cuts/data.md).

## Cutouts and holes

### Base piece

The piece a cutout or drill hole cuts, linked with the face through `baseObject`. It can be a profile, a trim, another
cutout or drill hole, or a tube of a Folded Bar. Any `Part::FeaturePython` with `baseObject` counts as a cutout. Code:
`freecad/maxproframe/extruded_cutout.py:ExtrudedCutout`, `freecad/maxproframe/_utils.py:is_extrudedcutout`. See
[cutouts and holes](features/cutouts-and-holes/README.md).

### Cut type

`CutType`: `Through All`, `Distance` (depth `ExtrusionLength`) or `One wall`. A new cutout starts at `Through All`
and a new drill hole at `One wall`. Code: `freecad/maxproframe/extruded_cutout.py:CUT_TYPES`, `cut_tools`,
`freecad/maxproframe/drill_hole.py:DEFAULT_CUT_TYPE`. See [cutouts states](features/cutouts-and-holes/states.md#cuttype).

### Cutout

A parametric cut (labelled `<Name>_Ex`) that removes the closed shapes of a sketch from one planar face of a piece.
The UI calls it *Cutout / Hole*. Code: `freecad/maxproframe/extruded_cutout.py:ExtrudedCutout`,
`freecad/maxproframe/create_extruded_cutout_tool.py:make_extruded_cutout`. See
[cutouts and holes](features/cutouts-and-holes/README.md).

### Cutout pattern

Extra copies of a cutout's shapes along the profile: `AlongBackwardCount`/`Pitch` before the sketch and
`AlongForwardCount`/`Pitch` after it. Code: `freecad/maxproframe/extruded_cutout.py:PATTERN_SIDES`,
`_add_pattern_properties`. See [cutouts data](features/cutouts-and-holes/data.md).

### Cutout warning

`CutoutWarning`, a read-only text of a cutout that is set when its sketch, or some copies of its pattern, cut nothing of a
straight piece. Code: `freecad/maxproframe/extruded_cutout.py:ExtrudedCutout`. See
[cutouts states](features/cutouts-and-holes/states.md#cutout-warning).

### Drill hole

A cutout without a sketch (labelled `<Name>_Dh`) that drills round holes of `Diameter` into one planar face, placed
from a [reference marker](#reference-marker). It subclasses `ExtrudedCutout`, so the cut list, the IDs and the trims
treat it as a cutout. Code: `freecad/maxproframe/drill_hole.py:DrillHole`, `make_drill_hole`. See
[cutouts flows](features/cutouts-and-holes/flows.md#drill-holes-with-a-pattern).

### Guided cutout

The three-step way to create a cutout: pick a face, draw in the sketch the tool opens on it (the face outline is
already there as external geometry), then set the depth in a panel that opens when the sketch closes. Code:
`freecad/maxproframe/create_extruded_cutout_tool.py:CutoutTaskPanel`, `_DepthAfterSketch`,
`CreateExtrudedCutoutTaskPanel`. See [cutouts flows](features/cutouts-and-holes/flows.md#guided-cutout).

### Hole pattern

The grid of a drill hole: a count and a pitch on each side of the first hole, along and across the profile
(`AlongBackward`, `AlongForward`, `AcrossBackward`, `AcrossForward`). There are at most `MAX_HOLES` (1000) holes.
Code: `freecad/maxproframe/drill_hole.py:PATTERN_SIDES`, `pattern_positions`. See
[cutouts data](features/cutouts-and-holes/data.md).

### Measured piece

The piece whose length a cutout reports. It is the nearest piece under the cutout that sets its own length (tabs or
fingers), otherwise the trimmed profile it cuts, otherwise the profile. Code:
`freecad/maxproframe/extruded_cutout.py:measured_piece`. See [cutouts data](features/cutouts-and-holes/data.md).

### Offset along, offset across

`OffsetAlong` and `OffsetAcross`: the distances from the reference point to the first hole, along and across the
profile. With `CenterAlong` or `CenterAcross` set, the distance is measured from the middle of the face. Code:
`freecad/maxproframe/drill_hole.py:DrillHole`, `_add_center_properties`. See
[cutouts states](features/cutouts-and-holes/states.md#drill-hole-reference).

### One wall

The cut type that goes through only the wall under the face, as deep as that wall is. The thinnest reading is used,
so a hole over a perpendicular wall does not run through the profile. Code:
`freecad/maxproframe/extruded_cutout.py:one_wall_depth`, `wall_thickness`. See
[cutouts states](features/cutouts-and-holes/states.md#cuttype).

### Reference marker

One of the clickable points the Drill Hole panel draws on the picked face: its corners, the middles of its straight
edges and its centre. A four-sided face has nine. The filled marker is the point the offsets are measured from.
Code: `freecad/maxproframe/create_drill_hole_tool.py:DrillHoleTaskPanel._markers`, `marker_at`. See
[cutouts states](features/cutouts-and-holes/states.md#reference-marker).

### Reference snapshot

A drill hole's hidden record of its reference, local to the profile: `ReferencePoint`, `ReferenceNormal`,
`ReferenceName`, `ReferenceAnchor` and `ReferenceSide`. It lets the hole find its vertex and face again after
FreeCAD renames them. Code: `freecad/maxproframe/drill_hole.py:DrillHole`, `_resolve_vertex`, `_resolve_face`. See
[cutouts states](features/cutouts-and-holes/states.md#drill-hole-reference).

### Reference warning

`ReferenceWarning`, a read-only text that is set when the reference vertex is gone and the hole kept its place, or when
some holes of a pattern cut nothing.
Code: `freecad/maxproframe/drill_hole.py:DrillHole`. See
[cutouts states](features/cutouts-and-holes/states.md#drill-hole-reference).

## Joints

### Clearance (Interlock)

The `Clearance` of an Interlock. For fingers, it opens every mating face pair by the whole value, half on each piece.
For tabs, it grows each slot by the whole value, half on each side of the tab. Compare
[Clearance (folded corner)](#clearance-folded-corner) and [Trim gap](#trim-gap). Code:
`freecad/maxproframe/interlock_geometry.py:FingerSettings`, `TabSettings`. See [joints data](features/joints/data.md).

### Crossbar, rail

The two tubes of a [T joint](#tabs-at-a-t-joint). The crossbar (`PieceA`, face `CrossbarFace`) butts against the rail
(`PieceB`, face `RailFace`). The crossbar gets the tabs and the rail gets the slots. Code:
`freecad/maxproframe/tab_interlock.py` (module docstring), `tab_order`. See [joints flows](features/joints/flows.md).

### Face snapshot

The plane of a picked face (point, normal and section anchor shift), stored local to the profile of its tube. An
Interlock uses it to find the face again after FreeCAD renames or loses it. Code:
`freecad/maxproframe/tab_interlock.py:face_snapshot`, `found_face`. See [joints data](features/joints/data.md#face-snapshots).

### Finger depth

`Depth` of a Fingers Interlock: the depth of the finger band. 0 means *Automatic*, the automatic step depth of a
stepped corner. Code: `freecad/maxproframe/interlock_geometry.py:FingerSettings`,
`freecad/maxproframe/unfolded_geometry.py:automatic_step_depth`. See [joints data](features/joints/data.md).

### Fingers at a folded corner

An Interlock of kind `Fingers` on a corner of a Folded Bar. The inner wall band is split along the bend axis into
fingers that alternate between the two segments. They are cut in the bar's unfold, so this kind has no pieces. Code:
`freecad/maxproframe/interlock.py:make_interlock`, `on_folded_corner`,
`freecad/maxproframe/folded_bar.py:corner_interlocks`. See [joints flows](features/joints/flows.md).

### Fingers at an End Miter corner

An Interlock of kind `Fingers`, marked `AtEndMiter`, between two separate tubes that are each cut by an End Miter
against the other. Each tube gets a finger piece (`_Fg`). Code:
`freecad/maxproframe/miter_finger_interlock.py:make_miter_fingers`, `freecad/maxproframe/interlock.py:MITER_MARKER`,
`is_miter_interlock`. See [joints states](features/joints/states.md#interlock-variant-kind-and-atendmiter).

### Flip (Interlock)

`Flip` of a Fingers Interlock: it gives the first finger to the other tube (at a folded corner, to the segment after
instead of the one before). Compare [Step depth, step flip](#step-depth-step-flip). Code:
`freecad/maxproframe/interlock_geometry.py:FingerSettings`. See [joints data](features/joints/data.md).

### Give back

What happens when an Interlock piece is removed: whatever linked it (a later cutout, trim, target, Folded Bar or
another Interlock) links the piece under it instead, on the same elements, and that piece is shown again. Code:
`freecad/maxproframe/tab_interlock.py:give_back`. See [joints flows](features/joints/flows.md#delete-an-interlock-or-a-bar).

### Inner wall, inner vertex

At a corner, the walls of the two tubes that face the inside of the turn, and the vertex where they meet. Fingers are
cut there. Code: `freecad/maxproframe/interlock_geometry.py:FingerSettings`,
`freecad/maxproframe/create_interlock_tool.py:picked_corner`. See [joints](features/joints/README.md).

### Interlock

A shapeless `App::FeaturePython` that adds laser-cut locating shapes (fingers or tabs) between the two faces of a
joint. It holds the links and settings. Its [Interlock pieces](#interlock-piece), or the bar's unfold, carry the
shapes. Code: `freecad/maxproframe/interlock.py:Interlock`,
`freecad/maxproframe/create_interlock_tool.py:InterlockTaskPanel`. See [joints](features/joints/README.md).

### Interlock highlight

A Coin overlay that draws the two faces of an Interlock (orange and blue) and its corner mark over the 3D view. It is
shown in the Interlock panel and whenever exactly one Interlock is selected. Nothing is saved. Code:
`freecad/maxproframe/interlock_highlight.py:InterlockOverlay`, `TreeSelection`. See
[joints states](features/joints/states.md#highlight-tree-selection).

### Interlock piece

A cutout-like piece on top of a tube's stack that makes an Interlock real: `TabPiece` (`_Tb`, tabs fused on the
crossbar), `SlotPiece` (`_Sl`, slots cut in the rail) and `FingerPiece` (`_Fg`). `InterlockRole` tells them apart.
Code: `freecad/maxproframe/tab_interlock.py:TabPiece`, `SlotPiece`,
`freecad/maxproframe/miter_finger_interlock.py:FingerPiece`. See [joints data](features/joints/data.md).

### Kind

`Kind` of an Interlock: `Fingers` or `Tabs`, the keys of the registry `KINDS`. Each kind is a frozen settings class
with its own checks. Code: `freecad/maxproframe/interlock_geometry.py:KINDS`, `FingerSettings`, `TabSettings`. See
[joints states](features/joints/states.md#interlock-variant-kind-and-atendmiter).

### Tab length

`length` of a Tabs Interlock: how far the tab goes across the rail wall, measured from the rail's outer face. 0 means
*Automatic*, the rail wall thickness, so the tab ends flush with the inside face. Code:
`freecad/maxproframe/interlock_geometry.py:TabSettings`. See [joints data](features/joints/data.md).

### Tabs at a T joint

An Interlock of kind `Tabs`: the [crossbar](#crossbar-rail) wall ends in tabs that pass through slots cut in the rail
wall. Code: `freecad/maxproframe/tab_interlock.py:make_tab_interlock`, `freecad/maxproframe/tab_geometry.py:make_tabs`.
See [joints flows](features/joints/flows.md).

### Tip, tip size (Interlock)

The shape of the end corners of each finger or tab, in the wall plane: `Square`, `Chamfer` or `Round`. `TipSize` is the
chamfer leg or the radius. Compare [Tip (Folded Bar)](#tip-folded-bar). Code:
`freecad/maxproframe/interlock_geometry.py:TIPS`, `FingerSettings`, `TabSettings`. See [joints data](features/joints/data.md).

## Folded bars

### Base tube

The tube profile that a segment of a Folded Bar is made from, kept in `BaseTubes`. If a segment's piece is removed
without being released, the segment falls back to its tube. Code: `freecad/maxproframe/folded_bar.py:bar_tubes`. See
[folded bars states](features/folded-bars/states.md#segment-which-piece-it-folds).

### Bend allowance

The length of outer wall that one bend uses in the unfold: θ·(r + K·t), where θ is the bend angle, r the inside
radius, K the [K-factor](#k-factor) and t the wall thickness. Code: `freecad/maxproframe/unfolded_geometry.py` (module
docstring, `allowance`). See [folded bars](features/folded-bars/README.md#how-a-corner-folds).

### Chain, segment

The ordered tubes of a Folded Bar (`Chain.segments`) and the corners between them (`Chain.corners`). A closed chain
stays open at one corner. Each `Segment` records its profile and its current [tip](#tip-folded-bar). Code:
`freecad/maxproframe/folded_chain.py:build_chain`, `Chain`, `Segment`, `ChainError`. See
[folded bars states](features/folded-bars/states.md#chain-open-bar-and-closed-frame).

### Clearance (folded corner)

`Clearance` of a Folded Corner: half on each side of the notch flanks and the key, and the whole value on the relief
arcs. It also opens the step faces. Code: `freecad/maxproframe/unfolded_geometry.py:CornerSettings`. See
[folded bars data](features/folded-bars/data.md).

### Cut at a fold

An End Miter, Extend / Cut or Notch between the two tubes of one folded corner. It would remove what the fold keeps.
Extend / Cut refuses it, and the bar finds it with `cuts_at_folds`. Code:
`freecad/maxproframe/folded_chain.py:cuts_at_folds`, `freecad/maxproframe/create_extend_cut_tool.py:fold_problem`. See
[folded bars states](features/folded-bars/states.md).

### Developed length

`DevelopedLength`: the length of the bar's straight unfold. The BOM and the cut list use it as the length of the
Folded Bar. Code: `freecad/maxproframe/folded_bar.py:FoldedBar`, `warn_if_longer_than_stock`. See
[folded bars data](features/folded-bars/data.md).

### Extend a folded bar

While a bar is being edited, a clicked tube that meets one end of the bar is added at that end. In the new-bar panel,
clicking another Folded Bar edits that bar instead. Code:
`freecad/maxproframe/create_folded_bar_tool.py:FoldedBarTaskPanel._extend`, `_extend_other`. See
[folded bars flows](features/folded-bars/flows.md#extend-a-folded-bar).

### Folded Bar

One tube that is laser-notched and bent at each corner. It replaces a chain of square or rectangular hollow profiles
that meet end to end. For the BOM, cut list and IDs it is one piece. Code:
`freecad/maxproframe/folded_bar.py:FoldedBar`, `freecad/maxproframe/folded_chain.py:FOLDABLE_FAMILIES`. See
[folded bars](features/folded-bars/README.md).

### Folded Corner

A shapeless `App::FeaturePython` that holds the settings of one corner of a bar (`PieceA`, `PieceB`, `OuterRadius`,
`KFactor`, `Joint`, …). The bar links it, so editing it recomputes the bar. Code:
`freecad/maxproframe/folded_corner.py:FoldedCorner`, `SETTINGS_PROPERTIES`. See
[folded bars states](features/folded-bars/states.md#folded-corner-role-and-joint).

### Free-end tubes

The tubes at the two free ends of an open bar. When a whole bar is picked in End Miter or Extend / Cut, it stands for
these tubes. A closed frame has none. Code: `freecad/maxproframe/folded_bar_ends.py:free_end_tubes`, `is_whole_bar`.
See [folded bars](features/folded-bars/README.md).

### Joint (Miter / Stepped)

`Joint` of a Folded Corner. With `Miter` the inner wall is cut at θ/2. With `Stepped` the inner wall band,
[step depth](#step-depth-step-flip) deep, is cut with tube cross-sections. Code:
`freecad/maxproframe/unfolded_geometry.py:CornerSettings`, `JOINTS`. See
[folded bars states](features/folded-bars/states.md#folded-corner-role-and-joint).

### K-factor

`KFactor`: where the neutral axis sits in the wall (0 < K ≤ 1). 0 means automatic, by DIN 6935:
K = 0.325 + 0.25·log10(r/t), and 0.5 from r/t = 5 up. Code: `freecad/maxproframe/unfolded_geometry.py:automatic_k_factor`.
See [folded bars data](features/folded-bars/data.md).

### Key

`Key` and `KeyDiameter`: an interlocking half circle in the [V notch](#v-notch), a tab on one flank and a socket in
the other. A diameter of 0 means a quarter of the depth across the bent wall. Code:
`freecad/maxproframe/unfolded_geometry.py:CornerSettings`, `KEY_DIAMETER_RATIO`. See
[folded bars](features/folded-bars/README.md#how-a-corner-folds).

### Open corner

The corner where a closed frame stays open (`Open` on its Folded Corner). The bar starts and ends there, and that
corner does not fold. Code: `freecad/maxproframe/folded_corner.py:FoldedCorner`,
`freecad/maxproframe/folded_bar.py:open_corner`. See
[folded bars states](features/folded-bars/states.md#chain-open-bar-and-closed-frame).

### Outer radius, inside radius

`OuterRadius` is the bend radius seen outside the bend. The inside radius is the outer radius minus the wall
thickness. Code: `freecad/maxproframe/unfolded_geometry.py:CornerSettings`,
`freecad/maxproframe/folded_corner.py:FoldedCorner`. See [folded bars data](features/folded-bars/data.md).

### Relief

A curved cut next to the bent wall at each corner, always made, with the inside radius of the corner. Code:
`freecad/maxproframe/unfolded_geometry.py` (module docstring). See
[folded bars](features/folded-bars/README.md#how-a-corner-folds).

### Step depth, step flip

`StepDepth` is how deep the inner wall band of a `Stepped` corner is. 0 means automatic: the larger of the wall
thickness and the outer corner radius of the section. `StepFlip` gives the band that covers the overlap to the
segment after instead of the one before. Code: `freecad/maxproframe/unfolded_geometry.py:CornerSettings`,
`automatic_step_depth`. See [folded bars data](features/folded-bars/data.md).

### Tangent hinge

`TangentHinge`: start the notch and the relief where the rounded edges of the tube section end, so those edges bend
with the outer wall. When it is off, they start at the wall thickness. Code:
`freecad/maxproframe/unfolded_geometry.py:CornerSettings`, `hinge_height`. See
[folded bars data](features/folded-bars/data.md).

### Tip (Folded Bar)

The current top of a tube's [piece stack](#piece-stack): the [newest piece](#newest-piece) built on that tube, which
the bar folds. Compare [Tip, tip size (Interlock)](#tip-tip-size-interlock). Code:
`freecad/maxproframe/folded_bar.py:bar_tips`, `freecad/maxproframe/folded_chain.py:Segment`. See
[folded bars states](features/folded-bars/states.md#segment-which-piece-it-folds).

### Unfolded Bar

The straight solid of a Folded Bar, from X = 0 along +X at the document origin, labelled `<bar>_Unfolded`. It is
exported (STEP, IGES, BREP) for a tube laser and is not counted as a separate piece. Code:
`freecad/maxproframe/folded_bar.py:UnfoldedBar`, `make_unfolded_bar`, `freecad/maxproframe/_utils.py:is_unfoldedbar`.
See [folded bars flows](features/folded-bars/flows.md#unfold-a-bar).

### V notch

The cut in the walls that are not bent at a corner. Its flanks meet when the corner folds. Code:
`freecad/maxproframe/unfolded_geometry.py:unfold`. See [folded bars](features/folded-bars/README.md#how-a-corner-folds).

## Profile pattern

### Between faces

A pattern mode: `Count` pieces, the original included, between two planar faces with equal free gaps. The piece itself
moves to the slot next to the first face through its profile's `OffsetX`/`OffsetY`. Code:
`freecad/maxproframe/profile_pattern.py:BETWEEN_FACES`, `between_faces_moves`, `move_piece`. See
[pattern states](features/profile-pattern/states.md#mode-and-sense).

### Count and pitch

A pattern mode: `Count` copies, `Pitch` apart centre to centre, in the chosen [sense](#sense). The piece does not move.
Code: `freecad/maxproframe/profile_pattern.py:COUNT_AND_PITCH`, `count_and_pitch_steps`. See
[pattern states](features/profile-pattern/states.md#mode-and-sense).

### Gap, spacing

Read-only results of *Between faces*: `Gap` is the free room between neighbouring pieces and to the faces. `Spacing`
is the centre-to-centre distance. Code: `freecad/maxproframe/profile_pattern.py:ProfilePattern`. See
[pattern data](features/profile-pattern/data.md#derived-values).

### Newest piece

The last piece built on a piece: the end of the chain of trims, cutouts and drill holes made from it. Where the chain
branches, the shown end is taken. Patterns and Folded Bars link it. Code:
`freecad/maxproframe/profile_pattern.py:newest_piece`, `freecad/maxproframe/drill_hole.py:_builds_on`. See
[pattern flows](features/profile-pattern/flows.md).

### NewestPieceObserver

The [PieceFollower](#piecefollower) that relinks every pattern's copies to the newest piece before a recompute. After
Undo or Redo it also remembers the elements again and shows the newest piece. Code:
`freecad/maxproframe/profile_pattern.py:NewestPieceObserver`, `follow_newest_pieces`. See
[recompute and observers](features/recompute-and-observers/README.md).

### Pattern copy

One `App::Link` a pattern keeps in `Copies`. It links the piece, and the BOM, cut list and piece table count it as one
more piece with the piece's ID. Code: `freecad/maxproframe/create_link.py:add_link`,
`freecad/maxproframe/_utils.py:is_pattern_link`. See [pattern states](features/profile-pattern/states.md#copy-link).

### Piece (Profile Pattern)

`Piece`: the object a pattern repeats. It can be a profile, trim, cutout, drill hole or whole Folded Bar. Code:
`freecad/maxproframe/profile_pattern.py:ProfilePattern`,
`freecad/maxproframe/create_profile_pattern_tool.py:is_piece`. See [pattern data](features/profile-pattern/data.md).

### Profile Pattern

An `App::FeaturePython` that repeats one piece as Links along a straight edge (`Edge`), by
[count and pitch](#count-and-pitch) or [between faces](#between-faces). Code:
`freecad/maxproframe/profile_pattern.py:ProfilePattern`, `make_profile_pattern`. See
[profile pattern](features/profile-pattern/README.md).

### Remembered element

The direction edge and the two faces of a pattern, recorded in the frame of their profile's path. When a resize makes
FreeCAD lose or reassign their names, the pattern finds them again. The record is kept in memory only. Code:
`freecad/maxproframe/profile_pattern.py:_KEPT_ELEMENTS`, `remember_elements`, `find_element`. See
[pattern states](features/profile-pattern/states.md#remembered-element-edge-or-face).

### Sense

`Sense` in Count and pitch mode: `Edge sense`, `Inverted` (against the edge) or `Symmetric` (`Count` on each side).
Code: `freecad/maxproframe/profile_pattern.py:SENSES`. See [pattern states](features/profile-pattern/states.md#mode-and-sense).

## Parametric line

### Direction

`Direction` of a parametric line. `Vertex2` joins two vertices. `+X` … `-Z`, `Custom` (`CustomDirection`) and `Angle`
(an angle in a global plane) run from `Vertex1` for `Length`. Code:
`freecad/maxproframe/parametric_line.py:DIRECTIONS`, `AXES`, `PLANES`. See
[parametric line states](features/parametric-line/states.md#direction-mode).

### Drag, plane squares

In the panel, the global XY, XZ and YZ planes are drawn as squares at the start of the newest line. A click on one
(or `P`) starts a drag in that plane. The angle snaps every 15° and the length to 10 mm (1 mm with Shift). Code:
`freecad/maxproframe/parametric_line_drag.py:ViewDrag`, `snapped_direction`. See
[parametric line states](features/parametric-line/states.md#drag-interaction-create-panel-only).

### Drag anchor

The start of the newest line in the panel, where the plane squares are drawn and the drag starts. There is none until
a line exists. Code: `freecad/maxproframe/parametric_line_panel.py:ParametricLineTaskPanel.drag_anchor`. See
[parametric line flows](features/parametric-line/flows.md#drag-to-set-direction-and-length).

### Edge-on plane

A plane square seen within 10° of edge-on. It is dimmed and cannot be clicked. Code:
`freecad/maxproframe/parametric_line_drag.py:EDGE_ON_ANGLE`, `edge_on`. See
[parametric line states](features/parametric-line/states.md#drag-interaction-create-panel-only).

### Global link

A vertex link of type `App::PropertyLinkSubGlobal`. A Part that receives the line therefore does not pull in the
profiles whose vertices it measures. Code: `freecad/maxproframe/parametric_line.py:LINK_TYPE`. See
[parametric line data](features/parametric-line/data.md).

### Parametric line

A skeleton segment (`Part::FeaturePython`) that profiles can use as a path. It either joins two vertices or runs from
one vertex along a direction for a length, and its ends follow the vertices it links. Code:
`freecad/maxproframe/parametric_line.py:ParametricLine`, `make_line_from_vertex`. See
[parametric line](features/parametric-line/README.md).

## Libraries

### Asset provenance

The `FF_Provenance` (library root), `FF_AssetId`, `FF_ObjectName` and `FF_AssetPath` properties that tag a section
sketch imported into a project document, so the same asset is found again. Code:
`freecad/maxproframe/section_library.py:get_or_import_section_sketch`. See [libraries data](features/libraries/data.md).

### Canonical family

The geometry family a catalog family key stands for, stored as `canonical_family`. If it is absent, the key is its
own canonical family. Code: `freecad/maxproframe/library_manager.py:get_canonical_family`. See
[libraries data](features/libraries/data.md).

### Catalog, manifest

The JSON content of a library: family keys mapping to sizes, plus `_metadata` (`name`, `material`, `density`,
`is_folder`). In a folder library this is the `library.json` file. Stock catalogs have no `_metadata`, so their name and
material are derived. Code: `freecad/maxproframe/library_manager.py:LibraryManager._extract_library_metadata`,
`_validate_folder_catalog_data`. See [libraries data](features/libraries/data.md).

### Folder library

A user library kept as a directory holding `library.json` and `sections/`, registered in the
[library registry](#library-registry). It is shown as `[Folder]`. It is the only kind that can be exported as a
[Library ZIP](#library-zip). Code: `freecad/maxproframe/library_manager.py:LibraryManager.create_folder_library`,
`register_folder_library`, `freecad/maxproframe/library_archive.py:export_library_zip`. See [folder libraries](folder-libraries.md) and [libraries states](features/libraries/states.md#library).

### Legacy user library

A single `<user_dir>/*.json` catalog, shown as `[User]`. The manager window still reads, saves and deletes these, but
never creates one. Code: `freecad/maxproframe/library_manager.py:LibraryManager.save_user_library`,
`freecad/maxproframe/library_manager_dialog.py` (`is_user` tag). See [libraries](features/libraries/README.md#open-questions).

### Library registry

`<user_dir>/.registry/folders.json`: the list of registered folder library paths. A corrupt file raises an error
instead of being read as empty. Code: `freecad/maxproframe/library_manager.py:LibraryManager._load_registry`,
`_save_registry`. See [libraries data](features/libraries/data.md).

### Library ZIP

The exchange format of a folder library: `library.json` plus exactly the declared `sections/*.FCStd`. Limits are
4096 members, 64 MiB per member and 256 MiB in total. Code:
`freecad/maxproframe/library_archive.py:export_library_zip`, `import_library_zip`. See [library ZIP](library-zip.md)
and [libraries data](features/libraries/data.md#library-zip).

### Section asset

The file `sections/sec_<32 hex>.FCStd` in a folder library that holds the autonomous sketch of one Custom Profile
size. It is published once and never rewritten in place. Code:
`freecad/maxproframe/section_capture.py:save_section_asset`,
`freecad/maxproframe/section_library.py:resolve_and_validate_asset_path`. See
[libraries states](features/libraries/states.md#section-asset-file).

### Section edit session

An autonomous working copy of a section sketch opened for editing in FreeCAD. The published asset is never exposed to
direct changes, and applying the edit publishes a new asset. Code:
`freecad/maxproframe/section_library.py:SectionEditSession`. See
[libraries states](features/libraries/states.md#custom-profile-edit-session).

### Size (code)

A key under a family's `sizes`. It is the code shown to the user and must be unique in its family. A profile stores it in `SizeName`. Code: `freecad/maxproframe/library_manager_dialog.py:ProfileLibraryManagerDialog`,
`freecad/maxproframe/profile.py:Profile`. See [libraries data](features/libraries/data.md).

### Staged asset

A section asset the manager has added or marked for removal but not yet saved (`_staged_new_assets`,
`_staged_deleted_assets`). Save publishes new assets and purges unreferenced ones. Switching library or closing
without saving removes the new assets. Code:
`freecad/maxproframe/library_manager_dialog.py:ProfileLibraryManagerDialog`. See
[libraries states](features/libraries/states.md#section-asset-file).

### Stock library

A read-only catalog bundled in `resources/profiles/`, shown as `[System]`. Code:
`freecad/maxproframe/library_manager.py:get_default_stock_profiles_dir`. See [libraries](features/libraries/README.md).

## Output

### Attached Link

`MaxProFrame_Link`: an `App::Link` with an attach extension, `PID` and version, for a part placed in an assembly (for
example a laser-cut part). It counts as a link in IDs and the BOM. Code: `freecad/maxproframe/create_link.py:add_link`,
`LinkCommand`, `freecad/maxproframe/_utils.py:is_link`. See [output flows](features/output/flows.md#attached-link).

### Bar plan

One cutting plan in the Cut List, shared by all stock bars whose grouped pieces are the same. Code:
`freecad/maxproframe/create_bom.py:identical_bars`, `make_cut_list`. See [output data](features/output/data.md).

### BOM

The *Bill of Materials* spreadsheet: one row per group of pieces with ID, family, size, length, both cut angles,
Ends, Drill/Cutout, quantity, material, weight and unit price. Code: `freecad/maxproframe/create_bom.py:make_bom`, `traverse_assembly`. See
[output flows](features/output/flows.md#bom-and-cut-list).

### Count suffix

The optional ` xN` that Populate IDs appends to an ID: the number of document pieces that carry that ID (for example
`12 x3`). Code: `freecad/maxproframe/populate_ids.py:COUNT_SUFFIX`, `update_counts`. See
[output data](features/output/data.md#id-text).

### Cut List

The spreadsheet of pieces packed into [stock bars](#stock-bar-stock-length-best-fit-decreasing), grouped into
[bar plans](#bar-plan). Code: `freecad/maxproframe/create_bom.py:make_cut_list`. See
[output flows](features/output/flows.md#bom-and-cut-list).

### Identical pieces

Pieces that get the same ID when that option is set: the same material, family and size, and finished solids with
the same measures (faces, volume, area, moments) wherever they are placed. Only pieces without a solid are compared by
length (a Folded Bar by developed length). Code: `freecad/maxproframe/populate_ids.py:group_identical_profiles`,
`shape_measures`. See [output flows](features/output/flows.md#populate-ids).

### Kerf

The saw blade width added to each piece when it is packed into a stock bar (`cut_size` = length + kerf). The default
is 1.0 (`Kerf` preference). Code: `freecad/maxproframe/best_fit.py:CutPart`,
`freecad/maxproframe/create_bom_tool.py:CreateBOMTaskPanel`. See [config](operations/config.md#output).

### Legend marks

The symbols explained under *Legend* in the BOM and Cut List sheets, for example `<` (the face the angle is seen on),
`+` (compound cut), the [Ends symbols](#ends-symbol), `@`, `P` and `*`. Code:
`freecad/maxproframe/create_bom.py:LEGEND`, `write_legend`. See [output data](features/output/data.md).

### MaxProFrame balloon

A `TechDraw::DrawViewBalloon` with a `TargetName` property that names the piece it marks. Its text is the piece ID.
Code: `freecad/maxproframe/create_edit_balloons_tool.py:create_balloon`, `is_maxproframe_balloon`. See
[output states](features/output/states.md#balloon).

### Numbering scheme

What Populate IDs numbers again: `fill_selection`, `fill_document`, `continue_document` or `start_at`. Code:
`freecad/maxproframe/populate_ids_tool.py:PopulateIDsTaskPanel`, `freecad/maxproframe/populate_ids.py:populate_ids`,
`IdGenerator`. See [output flows](features/output/flows.md#populate-ids).

### Numbering type

Numbers or letters for profiles and for links: `all_numbers`, `all_letters`, `number_for_profiles_letters_for_links`
or `letters_for_profiles_number_for_links`. Code: `freecad/maxproframe/populate_ids.py:NUMBERING_MODES`. See
[output flows](features/output/flows.md#populate-ids).

### PID

The piece ID property (`PID`, "Profile ID"). Populate IDs writes it on the [source](#source-of-a-piece). Trims,
cutouts and pattern copies take the ID of their profile or piece. Code:
`freecad/maxproframe/populate_ids.py:populate_ids`, `set_profile_pid`, `freecad/maxproframe/profile.py:Profile`. See
[output states](features/output/states.md#piece-id-pid).

### Piece Table

A spreadsheet with one row per ID (ID, piece, count, length, cut angles) for the pieces shown in one or more TechDraw
views, placed on the page. Running it again on the same views refreshes it. Code:
`freecad/maxproframe/piece_table.py:table_rows`, `write_table`,
`freecad/maxproframe/create_piece_table_tool.py:create_piece_table`. See [output states](features/output/states.md#piece-table).

### Source (of a piece)

The profile that holds a piece's ID: the profile under a trim or cutout, or a profile itself. A pattern copy has the
source of the piece it copies. Code: `freecad/maxproframe/populate_ids.py:profile_source`. See
[output](features/output/README.md).

### Stock bar, stock length, best fit decreasing

The Cut List packs pieces into bars of the stock length (`Stock Length`, default 6000). Pieces are taken longest first
(length + kerf), and each goes into the open bar it leaves the least room in, or into a new bar. Code:
`freecad/maxproframe/best_fit.py:best_fit_decreasing`, `Stock`. See [output flows](features/output/flows.md#bom-and-cut-list).

## Runtime: recompute and observers

### Auto preview

The *Update automatically* check box of a panel. When it is on, every change recomputes the preview. It is remembered
per tool as `<Tool> Auto Preview` (Miter, Extend Cut, Notch, Drill Hole, Folded Bar, Profile Pattern). Code:
`freecad/maxproframe/create_drill_hole_tool.py:DrillHoleTaskPanel` and the other panels. See
[config](operations/config.md#cuts-and-holes-auto-preview-and-last-values).

### Deferred button

An OK, Cancel or Apply pressed while a gated panel recomputes. The gate keeps the last one pressed and runs it after
the queued work. Code: `freecad/maxproframe/recompute_gate.py:RecomputeGate.defer`. See
[recompute states](features/recompute-and-observers/states.md#recompute-gate-one-per-gated-panel).

### Document mark

A [PieceFollower](#piecefollower)'s note that a document must be followed before its next recompute. It is set when
piece links change, an object is removed or restored, Undo or Redo runs, or a piece is shown or hidden. Code:
`freecad/maxproframe/observers.py:PieceFollower.wait`, `slotBeforeRecomputeDocument`. See
[recompute states](features/recompute-and-observers/states.md#piecefollower-document-mark-per-follower-per-document).

### Observer key

The name a shared observer is installed under, for example `folded_bar.NewPieceObserver`,
`profile_pattern.NewestPieceObserver`, `trimmed_profile.TrimPlacementObserver` or `interlock_highlight.TreeSelection`.
There is one observer per key, and it is replaced when the factory differs. Code:
`freecad/maxproframe/observers.py:ensure`. See
[recompute states](features/recompute-and-observers/states.md#shared-observer-lifetime-per-key).

### Panel-scoped observer

An observer that one panel or helper adds and removes itself, outside the registry. Examples are a task panel as a
selection observer, `_RecomputeEnd` and `_DepthAfterSketch`. Code:
`freecad/maxproframe/create_extruded_cutout_tool.py:_DepthAfterSketch`,
`freecad/maxproframe/create_folded_bar_tool.py:_RecomputeEnd`. See
[recompute flows](features/recompute-and-observers/flows.md#task-panel-closes-panel-scoped-observers-and-qt-wrappers).

### PieceFollower

The base document observer that has an object follow the newest piece built on its piece: `follow(doc)` runs before
the next recompute of a [marked](#document-mark) document. Code: `freecad/maxproframe/observers.py:PieceFollower`. See
[recompute and observers](features/recompute-and-observers/README.md).

### Pinned widget

A Python-owned top-level Qt widget kept in `_pinned` until Qt emits `destroyed`. Its wrapper is then invalidated, so
the garbage collector cannot delete it under a live pointer. Code:
`freecad/maxproframe/qt_lifetime.py:keep_alive_until_destroyed`. See
[recompute states](features/recompute-and-observers/states.md#qt-wrapper-of-a-python-owned-top-level-widget).

### Recompute gate

While a panel's own recompute runs, the gate queues clicks, timers and previews, and runs them in order when the
outermost hold ends. This avoids an OCC boolean starting inside that recompute and freezing FreeCAD. End Miter,
Extend / Cut, Notch and Drill Hole use it. Code: `freecad/maxproframe/recompute_gate.py:RecomputeGate`. See
[recompute states](features/recompute-and-observers/states.md#recompute-gate-one-per-gated-panel).

### Recompute MaxProFrame objects

The command `MaxProFrame_RecomputeFrameForgeObjects` (`M, R`). It recomputes every profile, trim, cutout and drill
hole of the active document, dependencies first. Code: `freecad/maxproframe/utilities.py:RecomputeFrameForgeObjectsCommand`.
See [recompute flows](features/recompute-and-observers/flows.md#recompute-maxproframe-objects-command).

### Teardown observer

The observer added after all the others. When the last open document closes, it removes them (with the GUI, from the
event loop). Code: `freecad/maxproframe/observers.py:Teardown`. See
[recompute states](features/recompute-and-observers/states.md#teardown-observer).

## Release and CI

### Blocking target

A CI target with `"blocking": true` in `ci/targets.json` (today `stable` and `26.3`). Its failures fail the workflow, while
`weekly` and `windows` are informative. Source: `ci/targets.json`, `.github/workflows/ci.yml`. See
[CI](ci.md#pinned-targets-citargetsjson).

### Gate job

`Native FreeCAD (<target>)`: one job per target that waits for all its shards and decides the target's result. The
`stable` gate is a required check. Source: `.github/workflows/ci.yml`. See [CI](ci.md#required-checks-and-gate-jobs).

### Pinned target

A FreeCAD build in `ci/targets.json`, fixed by exact URL and SHA-256 (never `latest`). The weekly pin is bumped by
`weekly-bump.yml`. Source: `ci/targets.json`, `ci/bump_weekly.py`. See [CI](ci.md#pinned-targets-citargetsjson) and
[NFR](architecture/nfr.md#compatibility).

### Release branch

The `release` branch that the FreeCAD Addon Manager installs. It holds only `package.xml`, `freecad/`, `README.md`,
`CHANGELOG.md` and `LICENSE*`. It is built locally on top of the previous release tip and is never pushed by CI.
Source: `tools/build_release_branch.py:RELEASE_FILES`, `RELEASE_DIRS`. See
[deploy and rollback](operations/deploy-and-rollback.md#deploy).

### Shard

One of the parallel jobs that a target's native suite is split into. Shard INDEX/COUNT runs its part of the
tests, dealt by measured time. Source: `ci/run_tests.py:sharded`, `ci/targets.json` `shards`, `ci/slow_tests.json`. See [CI](ci.md#parallel-shards).

## FreeCAD host terms

### App::Link

FreeCAD's link object, which shows another object without copying it. MaxProFrame uses it for
[pattern copies](#pattern-copy) and [Attached Links](#attached-link), both made by `add_link`. Code:
`freecad/maxproframe/create_link.py:add_link`.

### App::Part

FreeCAD's container with its own placement. *Create a Part* in the Create Profile panel puts the paths and their
profiles in one. A Part pulls in what its members link locally, which is why links are global or objects are placed
first (see [Container](#container)). Code: `freecad/maxproframe/create_profiles_tool.py:CreateProfileTaskPanel._part_for_source`.

### Document restore

`onDocumentRestored`: the proxy hook run when a document opens. MaxProFrame uses it to migrate old objects (add missing
properties, restore the tape length) and to install observers. Code: `freecad/maxproframe/profile.py:Profile`,
`freecad/maxproframe/folded_bar.py:FoldedBar`, and the other proxies. See
[profiles states](features/profiles/states.md#document-restore-migrations).

### Expression (Fx)

A FreeCAD formula bound to a property. Panel fields are bound to the edited object's properties, so the user can type
an expression there. Code: `freecad/maxproframe/expression_fields.py:bind`, `restore_expressions`. See
[profiles](features/profiles/README.md).

### FeaturePython

A document object whose behaviour is a Python *proxy* class. Pieces are `Part::FeaturePython` (they have a shape built
in `execute`). Interlock, Folded Corner and Profile Pattern are `App::FeaturePython` (no shape of their own). See
[C4 context](architecture/c4-context.md).

### Recompute

FreeCAD's update pass: it calls `execute` on touched objects in dependency order. An exception leaves the object
invalid with the error shown. Code: `freecad/maxproframe/profile.py:Profile.execute` and the other proxies. See
[errors](operations/errors.md#how-errors-reach-the-user).

### Report view

FreeCAD's message panel, where `App.Console.PrintError` and `PrintWarning` output appears. See
[errors](operations/errors.md#how-errors-reach-the-user).

### Task panel

A form shown in FreeCAD's task view with `Gui.Control.showDialog`. Most MaxProFrame commands open one, often added as a
selection observer while it is open. Code: for example `freecad/maxproframe/create_extend_cut_tool.py:show_panel`. See
[recompute flows](features/recompute-and-observers/flows.md).

### Transaction, Undo step

A named group of document changes that one Undo takes back, opened with `openTransaction` (for example "Add Profile",
"Create Drill Hole") and ended with `commitTransaction` or `abortTransaction`. Panels preview inside one and commit it
on OK. Code: `freecad/maxproframe/create_profiles_tool.py:CreateProfileTaskPanel.open`. See
[profiles states](features/profiles/states.md#create-panel-session).

### ViewProvider

The GUI side of a document object: its icon, tree children (`claimChildren`), what double-click opens (`setEdit`) and
what happens on delete. Code: for example `freecad/maxproframe/profile.py:ViewProviderProfile`,
`freecad/maxproframe/extruded_cutout.py:ViewProviderExtrudedCutout`.
