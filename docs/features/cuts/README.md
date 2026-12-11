---
title: Cuts — End Miter, Extend / Cut, Notch
owner: sclMAX
sources:
  - freecad/maxproframe/trimmed_profile.py
  - freecad/maxproframe/create_end_miter_tool.py
  - freecad/maxproframe/create_extend_cut_tool.py
  - freecad/maxproframe/create_notch_tool.py
  - freecad/maxproframe/cut_ends.py
  - freecad/maxproframe/miter_geometry.py
  - freecad/maxproframe/miter_joints.py
  - freecad/maxproframe/recompute_gate.py
verified: 0e7f30c
status: current
---

# Cuts

Cuts shape the ends of a profile against other profiles. Each cut is one parametric FreeCAD object, a **trim**
(`TrimmedProfile` proxy on a `Part::FeaturePython`, `freecad/maxproframe/trimmed_profile.py:TrimmedProfile`), that
wraps the piece it cuts and recomputes when that piece or its target changes. The value of
`TrimmedProfileType` picks the joint (`trimmed_profile.py:JOINTS`):

- **End Miter** (`MaxProFrame_EndMiter`, shortcut `M, M`): click two or more profiles, and the tool miters every
  corner they form. Each profile is cut, and optionally extended, up to the plane that bisects the corner
  (`create_end_miter_tool.py:CreateEndMiterCommand`, `miter_geometry.py:miter_plane`).
- **Extend / Cut** (`MaxProFrame_ExtendCut`, shortcut `M, E`): the profile end nearest a target (a planar face or a whole
  profile) is extended or cut so it ends on the target plane, with an optional gap
  (`create_extend_cut_tool.py:ExtendCutCommand`, `trimmed_profile.py:TrimmedProfile._extend_cut`).
- **Notch** (`MaxProFrame_Notch`, shortcut `M, N`): the target profile, optionally grown by a clearance, splits the
  profile. The piece that reaches the far end stays, so it fits the exact outline of the target
  (`create_notch_tool.py:NotchCommand`, `trimmed_profile.py:TrimmedProfile._notch`).

The commands sit in the `MaxProFrame` toolbar (`freecad/maxproframe/init_gui.py`, `toolbox_maxproframe`). The
step-by-step guide for users is [docs/tutorial.md](../../tutorial.md) (sections "Via End Miter Command", "Via Notch
Command", "Via Extend / Cut Command"). Terms are defined in the [glossary](../../glossary.md).

## Components (C4 level 3)

```mermaid
flowchart TB
    subgraph gui["FreeCAD GUI process: MaxProFrame workbench"]
        cmdM["CreateEndMiterCommand"]
        cmdE["ExtendCutCommand"]
        cmdN["NotchCommand"]
        panM["EndMiterTaskPanel"]
        panE["ExtendCutTaskPanel"]
        panN["NotchTaskPanel"]
        gate["RecomputeGate"]
        vp["ViewProviderTrimmedProfile"]
    end
    subgraph model["Document model"]
        mkM["make_end_miter_profile"]
        mkT["make_target_joint"]
        tp["TrimmedProfile proxy"]
        obs["TrimPlacementObserver"]
        geo["miter_geometry"]
        joints["miter_joints.find_joints"]
        ends["cut_ends"]
    end
    cmdM --> panM
    cmdE --> panE
    cmdN --> panN
    panN -->|"subclass of"| panE
    panM --> joints
    panM --> mkM
    panE --> mkT
    panM --> gate
    panE --> gate
    mkM --> tp
    mkT --> tp
    tp --> geo
    tp -->|"observers.ensure"| obs
    vp -->|"setEdit opens"| panM
    vp -->|"setEdit opens"| panE
    ends -->|"reads finished solid"| tp
    tp -->|"Shape.cut, BOPTools slice"| occ["FreeCAD Part / OCC (external)"]
```

| Component | Responsibility | Code |
|---|---|---|
| `CreateEndMiterCommand` | Opens the End Miter panel with the preselected pieces (a whole Folded Bar stands for its free-end tubes). | `freecad/maxproframe/create_end_miter_tool.py:CreateEndMiterCommand.Activated` |
| `EndMiterTaskPanel` | Lists members, plans joints (markers for joints and skipped points), previews the miters in one transaction, edits Extend and Gap of an existing miter and its partner miters. | `create_end_miter_tool.py:EndMiterTaskPanel` |
| `find_joints` | Finds two-member corners from path ends and reports points where three or more members meet (`SkippedPoint`). | `freecad/maxproframe/miter_joints.py:find_joints` |
| `make_end_miter_profile` | Creates one End Miter trim (`<Name>_Mt`) in the container of its body. | `create_end_miter_tool.py:make_end_miter_profile` |
| `ExtendCutCommand` / `ExtendCutTaskPanel` | Target plus profiles. Validates picks, previews live, Flip side (KeepEnd), Apply and continue, edit with an Fx-bound Gap. | `freecad/maxproframe/create_extend_cut_tool.py:ExtendCutTaskPanel` |
| `NotchCommand` / `NotchTaskPanel` | The Extend / Cut panel with a whole-profile target and auto preview off by default. | `freecad/maxproframe/create_notch_tool.py:NotchTaskPanel` |
| `make_target_joint` | Creates an Extend Cut or Notch trim (`<Name>_Tr`) in the container of its body. | `create_extend_cut_tool.py:make_target_joint`, `make_extend_cut_profile`, `create_notch_tool.py:make_notch_profile` |
| `TrimmedProfile` | Proxy: properties, `execute` dispatches to `_notch` / `_end_miter` / `_extend_cut`, copies profile data, tracks the target face of an Extend Cut. | `freecad/maxproframe/trimmed_profile.py:TrimmedProfile` |
| `TrimPlacementObserver` | Touches the trims whose body and target sit in different containers when one of those containers moves, and keeps the in-memory face memory across Undo / Redo. | `trimmed_profile.py:TrimPlacementObserver` |
| `ViewProviderTrimmedProfile` | Hides the wrapped bodies, shows the per-joint icon, opens the matching panel on double-click, and shows the body again on delete. | `trimmed_profile.py:ViewProviderTrimmedProfile` |
| `miter_geometry` | `Member` (path edge plus placed section), `MiterPlane` (extension prism, removal half-space, cut angle), `real_stretch`, `MiterError`. | `freecad/maxproframe/miter_geometry.py` |
| `RecomputeGate` | Holds clicks, previews and dialog buttons that arrive while a panel recomputes. Documented in [recompute and observers](../recompute-and-observers/README.md). | `freecad/maxproframe/recompute_gate.py:RecomputeGate` |
| `cut_ends` | Reads the cut angle of each end and the Ends symbol from the finished solid, for the BOM and the piece table. | `freecad/maxproframe/cut_ends.py:cut_ends` |

> Inferred: `cut_ends` lives with the cuts because it reads what the cuts produce, but its only callers are
> `create_bom.py` and `piece_table.py`, so it is documented here and consumed by [output](../output/README.md).

## Depends on / used by

- Uses: [profiles](../profiles/README.md) (every trim is built on a profile: `_utils.py:get_profile_from_trimmedbody`,
  its path edge via `TrimmedProfile.getTarget`), [folded bars](../folded-bars/README.md) (`folded_bar.segment_at`,
  `release_piece`, `folded_bar_ends.free_end_tubes`, `folded_chain.base_profile`),
  [recompute and observers](../recompute-and-observers/README.md) (`observers.ensure`, `RecomputeGate`),
  `ff_tools.py:place_in_container_of`, `expression_fields.py:bind` (Fx on the Gap while editing).
- Used by: [joints](../joints/README.md) (fingers need an End Miter corner:
  `miter_finger_interlock.py`, tabs read Extend Cut trims: `tab_interlock.py`), [cutouts and holes](../cutouts-and-holes/README.md)
  (a cutout can wrap a trim: `extruded_cutout.py`), [profile pattern](../profile-pattern/README.md)
  (`profile_pattern.py` reuses `_target_frame`, `_on_plane`, `face_normal`), [output](../output/README.md)
  (`CuttingAngleA/B`, `Length`, `cut_ends`, BOM warning in `create_bom.py`).
- Configuration: the remembered "Update automatically" check boxes `Miter Auto Preview`, `Extend Cut Auto Preview`
  and `Notch Auto Preview` (see [config](../../operations/config.md)).

## Findings

- The tutorial gives the Notch shortcut as `M, C` (`docs/tutorial.md`, "Via Notch Command", step 1). The code
  registers `M, N` (`create_notch_tool.py:NotchCommand.GetResources`).

## Open questions

- Should `TrimmedProfileType`, `KeepEnd`, `TrimmedBody` and `TrimmingBoundary` stay editable in the property editor?
  None of them is read-only (no `setEditorMode` in `trimmed_profile.py:TrimmedProfile.__init__`). See
  [states findings](states.md#findings). TBD (owner: sclMAX)
- Are `ApproxWeight` and `Price` of a trim meant to be those of the untrimmed profile? See [data](data.md#findings).
  TBD (owner: sclMAX)

## See also

[Data](data.md) · [States](states.md) · [Flows](flows.md) · [Errors](../../operations/errors.md) ·
[C4 context](../../architecture/c4-context.md) · [Docs map](../../README.md)
