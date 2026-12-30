---
title: Custom profiles
owner: sclMAX
sources:
  - freecad/maxproframe/custom_section_geometry.py
  - freecad/maxproframe/profile.py
  - freecad/maxproframe/create_profiles_tool.py
  - freecad/maxproframe/edit_profile_tool.py
  - freecad/maxproframe/section_library.py
  - freecad/maxproframe/section_capture.py
  - freecad/maxproframe/library_manager_dialog.py
  - freecad/maxproframe/sketch_section_dialog.py
  - freecad/maxproframe/dxf_section_dialog.py
  - freecad/maxproframe/profile_factory.py
verified: 95c3a0d0
status: current
---

# Custom Profiles

Custom profiles extrude any valid single-connected 2D sketch or face along a path, including hollow tubes and multi-hole sections. They are created with the standard Create Profile tool from the `Custom Profile` family of a folder library.

## Quick path

1. **Draw section:** Create a Sketch with a closed outer boundary and any number of closed interior holes.
2. **Add to a library:** In the Profile Library Manager, select a `Custom Profile` family of a folder library, then click **Capture Section** (a selected sketch is preselected) or **Import DXF**, enter a code, click **Add as Custom**, and then **Save Changes**. See [Folder Libraries](folder-libraries.md).
3. **Generate:** Open Create Profile, choose that library, the `Custom Profile` family and the section size, select the path edge(s) or set a length, then accept. The resulting profile extrudes the section along the path.
4. **Edit the profile:** Double-click the generated profile in the tree to open the profile editor, including for custom sections selected from a folder library. Accept commits profile changes; Cancel restores the previous state. Editing length keeps the section source and its holes intact.
5. **Parametric updates:** Editing the project's own copy of the section sketch (e.g. resizing holes or contours) updates the profile on recompute. The copy is the object in `obj.CustomProfile`, not shown in the tree. Editing the original sketch or the library does not change the profile.

## Supported and Rejected Topologies

MaxProFrame uses native `Part.makeFace` with `Part::FaceMakerBullseye` to validate and construct a single connected material region.

| Topology | Status | Behavior / Diagnostic |
|---|---|---|
| Single closed contour | Supported | Solid cross-section extruded along path. |
| Outer contour + 1 or more interior holes | Supported | Hollow cross-section; holes remain empty voids inside the solid. |
| Curved contours (circles, arcs, slots) | Supported | Analytic curved surfaces and volumes supported. |
| Underconstrained sketches | Supported | Constraints are optional; only solved geometry is checked. |
| Construction geometry | Supported | Construction lines and helper geometry are ignored. |
| `App::Link` to valid sketch or Face | Supported | Parametric link reference is preserved. |
| Prebuilt `Part.Face` with holes | Supported | Pre-existing faces accepted directly. |
| Disjoint outer loops | Rejected | `Custom profile must contain exactly one connected material region, got multiple disconnected regions` |
| Nested material island inside hole | Rejected | `Custom profile must contain exactly one connected material region, got multiple disconnected regions` |
| Open contours | Rejected | `Custom profile contains open contours; all contours must be closed` |
| Self-intersecting contour (e.g. bowtie) | Rejected | `Custom profile contours must not self-intersect` |
| Crossing or overlapping contours | Rejected | `Custom profile contours must not intersect or cross each other` |
| Empty or construction-only sketch | Rejected | `Custom profile source is empty or contains only construction geometry` |
| Non-coplanar contours | Rejected | `Custom profile contours are not coplanar` |

## Parametric Recomputation and State Preservation

- **Source Reference:** A library section is copied into the project as a hidden, independent sketch, and the profile links to it (`obj.CustomProfile`). Profiles of the same section share that copy. Later changes to the library do not update it.
- **Parametric Edits:** Changing sketch dimensions or modifying hole positions updates the profile volume and geometry on `doc.recompute()`.
- **Fault Tolerance:** If a sketch is modified into an invalid topology (e.g. an open contour or disconnected islands), profile execution halts with a deterministic diagnostic in `obj.getStatusString()`, leaving the previous valid shape, placement, and properties intact. Fixing the sketch restores the profile to `Valid` status.
- **Direct Acceptance Confirmation:** In the Create Profile dialog, clicking **OK** confirms the custom profile without requiring a prior click on **Apply**. First-time custom section imports run after the native confirmation callback returns, avoiding the RC crash during dialog closure. Creation errors are reported and the profile transaction is rolled back.
- **Scope:** Extrusion follows the standard MaxProFrame path normal mapping without arbitrary section-plane reorientation.
